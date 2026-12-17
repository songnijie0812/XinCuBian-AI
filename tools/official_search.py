"""
新厝邊 AI — Search Tool v0.5
可直接替換 tools/official_search.py 的整合版本。

流程：
1. STEP 10.6.3 多領域分類（AI 失敗時由關鍵字備援）。
2. 依多領域策略產生搜尋提示。
3. 執行 OpenAI Web Search。
4. STEP 10.5 網域分類、URL 正規化及去重。
5. STEP 10.6.2 多議題來源先驗排序。
6. STEP 10.6.4 建立四指標評估狀態；無證據時保持未知。
7. STEP 10.6.5 新網域登錄 pending，不會自動核准。

注意：success=True 只表示搜尋取得可用來源，不代表完成逐條事實查證。
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from openai import OpenAI
from search_integration import classify_and_build_strategy, integrate_sources
from source_registry import SourceRegistry


def _as_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        try:
            return value.model_dump()
        except Exception:
            return {}
    return {}


def _extract_all_sources(response: Any) -> list[Dict[str, Any]]:
    """合併 web_search sources 與 url_citation annotations，依 URL 去重。"""
    data = _as_dict(response)
    found = []
    by_url = {}

    def add(url: Any, title: Any = None, source_type: str = "web_search_source"):
        if not isinstance(url, str) or not url.strip():
            return
        url = url.strip()
        if url not in by_url:
            item = {
                "title": str(title or url),
                "url": url,
                "source_type": source_type,
            }
            by_url[url] = item
            found.append(item)
        elif title and by_url[url].get("title") == url:
            by_url[url]["title"] = str(title)

    for output_item in data.get("output") or []:
        item = _as_dict(output_item)
        if item.get("type") == "web_search_call":
            action = _as_dict(item.get("action"))
            for source in action.get("sources") or []:
                source = _as_dict(source)
                add(
                    source.get("url"),
                    source.get("title") or source.get("name"),
                    source.get("type") or "web_search_source",
                )
        elif item.get("type") == "message":
            for content in item.get("content") or []:
                content = _as_dict(content)
                for annotation in content.get("annotations") or []:
                    annotation = _as_dict(annotation)
                    if annotation.get("type") == "url_citation":
                        add(
                            annotation.get("url"),
                            annotation.get("title"),
                            "url_citation",
                        )
    return found


def _search_was_executed(response: Any) -> bool:
    data = _as_dict(response)
    return any(
        _as_dict(item).get("type") == "web_search_call"
        for item in data.get("output") or []
    )


def search_official(
    client: OpenAI,
    query: str,
    model: str = "gpt-4.1-mini",
    *,
    registry: Optional[SourceRegistry] = None,
    use_ai_topic_classifier: bool = True,
) -> Dict[str, Any]:
    """保留舊函式名稱及主要回傳欄位，方便既有 app.py 呼叫。"""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("搜尋內容不可為空")
    query = query.strip()

    # 先分類再搜尋，讓分類真正影響搜尋提示，而非只影響事後排序。
    topic_bundle = classify_and_build_strategy(
        query,
        client=client,
        use_ai=use_ai_topic_classifier,
        model=model,
    )
    classification = topic_bundle["classification"]
    strategy = topic_bundle["strategy"]

    topic_lines = []
    for topic in strategy.get("topics", []):
        priors = topic.get("source_priors", {})
        priority_text = "、".join(
            f"{key}={value:g}"
            for key, value in sorted(priors.items(), key=lambda pair: pair[1], reverse=True)
        )
        topic_lines.append(
            f"- {topic.get('topic_name')}（{topic.get('role')}）：{priority_text}"
        )
    strategy_text = "\n".join(topic_lines) or "- 一般生活資訊：優先找主管機關與原始資料"

    instructions = """
你是新厝邊 AI Agent 的生活資訊研究助手，服務對象包含在台灣生活的新住民。

研究原則：
1. 依使用者問題的各個面向尋找不同類型的可靠來源。
2. 法律、政策、申請資格、行政流程及官方統計，優先引用主管機關與原始法規。
3. 健保與醫療服務，優先查找健保署、衛福部及相關主管機關。
4. 社會經驗、文化處境及政策影響，可使用公共媒體、深度調查與學術研究補充。
5. 不同來源類型代表不同證據用途，不可混為同一種證據。
6. 不得只因來源排序較低就刪除重要的不同觀點或矛盾資訊。
7. 不得捏造資格、法規、費用、流程、日期、發布者或引用。
8. 重要事實旁保留可辨識的來源引用。
9. 區分官方規定、媒體報導、研究發現及尚待確認事項。
10. 使用繁體中文，尊重文化差異，不使用刻板印象。
11. 搜尋結果、來源分類及來源權重都不等於逐條事實查證完成。
12. 若資料不足，明確說明缺口，不要自行補完。

輸出格式：
一、搜尋主題
二、重點摘要
三、不同來源提供的資訊
四、可能的差異或衝突
五、尚待確認的事項
六、參考來源
""".strip()

    search_prompt = f"""
研究問題：
{query}

本次問題的議題分類與來源搜尋優先順序：
{strategy_text}

請依各議題面向分別尋找資料。主要議題優先，但不要忽略確實相關的次要議題。
上述分數是來源類型的檢索先驗，不是文章品質分數，也不是事實正確率。
請在重要事實旁保留來源引用。
""".strip()

    response = client.responses.create(
        model=model,
        instructions=instructions,
        tools=[{"type": "web_search", "search_context_size": "medium"}],
        tool_choice="required",
        include=["web_search_call.action.sources"],
        input=search_prompt,
    )

    raw_answer = getattr(response, "output_text", "") or ""
    raw_sources = _extract_all_sources(response)
    integrated = integrate_sources(
        raw_sources,
        query=query,
        classification=classification,
        registry=registry,
    )
    ranked_sources = integrated["sources"]
    search_executed = _search_was_executed(response)
    success = bool(search_executed and raw_answer.strip() and ranked_sources)

    if success:
        status = "sources_found"
        answer = raw_answer
        warning = (
            "已完成議題分類、來源分類及多議題優先排序。四項文章品質指標目前"
            "尚未取得足夠的逐篇評估證據；來源排序不代表事實查證完成。"
        )
    else:
        status = "no_usable_sources"
        answer = ""
        warning = (
            "搜尋未取得可用來源。為避免產生沒有來源支持的事實性摘要，"
            "本次不提供事實性答案。"
        )

    usage = getattr(response, "usage", None)
    usage_data = (
        usage.model_dump()
        if usage and hasattr(usage, "model_dump")
        else {}
    )

    return {
        "success": success,
        "search_executed": search_executed,
        "status": status,
        "warning": warning,
        "query": query,
        "answer": answer,
        "sources": ranked_sources,
        "source_summary": integrated["summary"],
        "topic_profile": integrated["primary_topic"],
        "topic_label": next(
            (
                item.get("topic_name")
                for item in classification.get("topics", [])
                if item.get("topic_id") == integrated["primary_topic"]
            ),
            "一般生活資訊",
        ),
        "topic_classification": classification,
        "search_strategy": strategy,
        "needs_topic_review": integrated["needs_review"],
        "usage": usage_data,
    }


def format_search_result(result: Dict[str, Any]) -> str:
    if not result.get("success"):
        return "# 資料查證未完成\n\n" + result.get("warning", "未取得足夠來源。")

    lines = [
        "# 新厝邊 AI｜資料搜尋結果",
        "",
        f"**主要議題：** {result.get('topic_label', '一般生活資訊')}",
        f"**分類需人工確認：** {'是' if result.get('needs_topic_review') else '否'}",
        "",
        result.get("answer", ""),
        "",
        "## 依多議題來源先驗排序",
    ]
    labels = {
        "official_law": "政府法規資料庫",
        "official_agency": "政府主管機關",
        "official_court": "司法機關",
        "official_news": "政府新聞／公告",
        "quality_media": "公共及深度調查媒體",
        "academic": "學術及專業研究",
        "general_media": "一般新聞媒體",
        "unknown": "未知來源（待審核）",
    }
    for index, source in enumerate(result.get("sources", []), 1):
        lines.extend([
            f"{index}. **{source.get('title', '未命名來源')}**",
            f"   類別：{labels.get(source.get('category'), source.get('category', '其他'))}",
            f"   來源優先級：{source.get('weight', 0)}",
            f"   網域審核：{source.get('registry_status', '未提供')}",
            f"   各議題分數：{source.get('topic_weights', {})}",
            f"   文章評估：{source.get('quality_evaluation', {}).get('score_status', 'unknown')}（未完成不計總分）",
            f"   網址：{source.get('url', '')}",
        ])

    summary = result.get("source_summary") or {}
    lines.extend([
        "",
        "## 來源統計",
        f"- 政府官方：{summary.get('official', 0)}",
        f"- 公共及深度調查媒體：{summary.get('quality_media', 0)}",
        f"- 學術研究：{summary.get('academic', 0)}",
        f"- 一般新聞：{summary.get('general_media', 0)}",
        f"- 未知來源：{summary.get('unknown', 0)}",
        f"- 待審核網域：{summary.get('pending_review', 0)}",
        "",
        f"> 注意：{result.get('warning', '')}",
    ])
    return "\n".join(lines)
