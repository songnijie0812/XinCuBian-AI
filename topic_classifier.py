"""
新厝邊 AI — Topic Classifier
STEP 10.6.3：多面向議題分類器。

功能：
- 支援一個問題命中多個領域（multi-label）。
- 區分主要議題與次要議題。
- 提供分類理由、命中關鍵字及信心提示。
- 可選擇使用 OpenAI Responses API 做語意分類。
- API 不可用、回傳格式錯誤或未啟用時，使用本機關鍵字分類作為備援。
- 分類結果可傳給 weight_config.py 取得各議題來源排序基準。

注意：
- 關鍵字分類是初步提示，不等於完整語意理解。
- AI 分類不代表事實查證，也不會替網站核准或決定文章可信度。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from topic_config import TOPIC_CONFIG, find_keyword_matches
from weight_config import get_topic_source_priors


DEFAULT_MODEL = "gpt-4.1-mini"


def _normalise_topic_result(
    raw: Any,
    query: str,
    *,
    method: str,
) -> Dict[str, Any]:
    """驗證並整理分類結果，只接受 topic_config.py 中已存在的領域 ID。"""
    if not isinstance(raw, dict):
        raise ValueError("分類結果必須是 JSON object")

    raw_topics = raw.get("topics", [])
    if not isinstance(raw_topics, list):
        raise ValueError("topics 必須是清單")

    valid_ids = set(TOPIC_CONFIG)
    cleaned = []
    seen = set()

    for item in raw_topics:
        if not isinstance(item, dict):
            continue

        topic_id = item.get("topic_id")
        if topic_id not in valid_ids or topic_id in seen:
            continue

        config = TOPIC_CONFIG[topic_id]
        subtopic_ids = set(config.get("subtopics", {}))
        raw_subtopics = item.get("subtopics", [])
        if not isinstance(raw_subtopics, list):
            raw_subtopics = []

        subtopics = []
        for sub in raw_subtopics:
            if isinstance(sub, str) and sub in subtopic_ids and sub not in subtopics:
                subtopics.append(sub)

        reason = item.get("reason", "")
        if not isinstance(reason, str):
            reason = ""
        reason = reason.strip()[:300]

        confidence = item.get("confidence", 0.5)
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            confidence = 0.5
        confidence = max(0.0, min(1.0, float(confidence)))

        cleaned.append({
            "topic_id": topic_id,
            "topic_name": config["name"],
            "role": "secondary",
            "subtopics": subtopics,
            "reason": reason or "AI 判定此領域與問題相關，建議人工確認。",
            "confidence": round(confidence, 2),
            "matched_keywords": [],
            "source_priors": get_topic_source_priors(topic_id),
        })
        seen.add(topic_id)

    # 主要議題必須是有效的已分類議題；否則依排序第一個作為主要議題。
    requested_primary = raw.get("primary_topic")
    primary_id = requested_primary if requested_primary in seen else (
        cleaned[0]["topic_id"] if cleaned else None
    )

    if primary_id:
        for item in cleaned:
            item["role"] = "primary" if item["topic_id"] == primary_id else "secondary"

    # 若沒有任何有效分類，保留未分類狀態，不猜測。
    needs_review = bool(raw.get("needs_review", False)) or not cleaned
    review_reason = raw.get("review_reason", "")
    if not isinstance(review_reason, str):
        review_reason = ""

    return {
        "query": query,
        "success": bool(cleaned),
        "method": method,
        "primary_topic": primary_id,
        "topics": cleaned,
        "needs_review": needs_review,
        "review_reason": review_reason.strip()[:300],
        "warning": (
            "分類結果僅供搜尋策略參考，不代表內容已完成事實查證。"
            if cleaned else
            "目前無法可靠分類；請補充問題或交由管理者確認。"
        ),
    }


def classify_with_keywords(query: str) -> Dict[str, Any]:
    """
    本機多標籤備援分類。
    依 topic_config.py 關鍵字命中數排序；相同命中數保留設定順序。
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("查詢內容不可為空")

    matches = find_keyword_matches(query)
    topics = []

    for index, match in enumerate(matches):
        topic_id = match["topic_id"]
        config = TOPIC_CONFIG[topic_id]
        matched_subtopic_ids = [
            item["id"] for item in match.get("matched_subtopics", [])
        ]

        topics.append({
            "topic_id": topic_id,
            "topic_name": config["name"],
            "role": "primary" if index == 0 else "secondary",
            "subtopics": matched_subtopic_ids,
            "reason": (
                "依據問題中出現的關鍵字初步判斷："
                + "、".join(match["matched_keywords"])
            ),
            "confidence": min(0.95, round(
                0.45 + 0.10 * match["match_count"], 2
            )),
            "matched_keywords": match["matched_keywords"],
            "source_priors": get_topic_source_priors(topic_id),
        })

    return {
        "query": query,
        "success": bool(topics),
        "method": "keyword_fallback",
        "primary_topic": topics[0]["topic_id"] if topics else None,
        "topics": topics,
        "needs_review": not bool(topics),
        "review_reason": (
            "" if topics else
            "沒有命中已設定的分類關鍵字；可能是新議題或需要補充關鍵字。"
        ),
        "warning": (
            "本次使用本機關鍵字進行初步分類，未使用 GPT 語意分類；"
            "分類結果僅供搜尋策略參考，不代表內容已完成事實查證。"
        ),
    }


def _build_ai_prompt(query: str) -> str:
    topic_lines = []
    for topic_id, config in TOPIC_CONFIG.items():
        subtopic_text = []
        for sub_id, sub in config.get("subtopics", {}).items():
            subtopic_text.append(
                f'{sub_id}={sub["name"]}'
            )
        topic_lines.append(
            f'- {topic_id}: {config["name"]}; 子議題：'
            + "、".join(subtopic_text)
        )

    return f"""
請將使用者問題分類到下列既有領域。允許多標籤，但只選擇確實相關的領域。
不得創造新的 topic_id 或 subtopic_id。

既有分類：
{chr(10).join(topic_lines)}

分類規則：
1. primary_topic 只能選一個最直接回答問題所需的主要領域。
2. 其他確實相關的領域列為次要議題。
3. 不要只因為問題提到「新住民」就自動加入法律、文化等領域。
4. 子議題只能使用該領域列出的 ID。
5. reason 用繁體中文簡短說明分類依據。
6. confidence 是 0 到 1 的分類信心，不是事實正確率。
7. 若問題太短、含糊或無法可靠歸類，回傳空 topics 並設定 needs_review=true。
8. 只輸出 JSON，不要 Markdown。

使用者問題：
{query}

JSON 格式：
{{
  "primary_topic": "既有 topic_id 或 null",
  "needs_review": false,
  "review_reason": "",
  "topics": [
    {{
      "topic_id": "既有 topic_id",
      "subtopics": ["既有 subtopic_id"],
      "reason": "分類理由",
      "confidence": 0.0
    }}
  ]
}}
""".strip()


def classify_topic(
    query: str,
    *,
    client: Any = None,
    use_ai: bool = False,
    model: str = DEFAULT_MODEL,
    fallback: bool = True,
) -> Dict[str, Any]:
    """
    分類入口。

    預設不呼叫 API，方便離線測試及避免額外費用。
    若 use_ai=True 且提供 OpenAI client，嘗試語意分類。
    AI 呼叫失敗時 fallback=True 會改用本機關鍵字分類。
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("查詢內容不可為空")

    query = query.strip()

    if use_ai:
        if client is None:
            if not fallback:
                raise ValueError("use_ai=True 時必須提供 OpenAI client")
        else:
            try:
                response = client.responses.create(
                    model=model,
                    input=_build_ai_prompt(query),
                )
                output_text = getattr(response, "output_text", "") or ""
                raw = json.loads(output_text)
                return _normalise_topic_result(
                    raw, query, method="openai_semantic"
                )
            except Exception as exc:
                if not fallback:
                    raise RuntimeError(f"AI 議題分類失敗：{exc}") from exc
                result = classify_with_keywords(query)
                result["method"] = "keyword_fallback_after_ai_error"
                result["review_reason"] = (
                    f"AI 分類未成功，已改用關鍵字備援。原因：{type(exc).__name__}"
                )
                result["needs_review"] = True
                return result

    return classify_with_keywords(query)


def get_search_strategy(classification: Dict[str, Any]) -> Dict[str, Any]:
    """
    將分類結果轉成搜尋策略提示。
    多個議題的來源基準分數會分別保留，不直接混成一個可信度分數。
    """
    if not isinstance(classification, dict):
        raise ValueError("classification 必須是字典")

    topic_strategies = []
    for topic in classification.get("topics", []):
        topic_id = topic.get("topic_id")
        if topic_id not in TOPIC_CONFIG:
            continue
        topic_strategies.append({
            "topic_id": topic_id,
            "topic_name": TOPIC_CONFIG[topic_id]["name"],
            "role": topic.get("role", "secondary"),
            "source_priors": get_topic_source_priors(topic_id),
        })

    return {
        "primary_topic": classification.get("primary_topic"),
        "topics": topic_strategies,
        "needs_review": bool(classification.get("needs_review", False)),
        "note": (
            "各議題來源基準分數應分別保留；若議題間出現不同或衝突主張，"
            "應分開呈現適用範圍，不可只用單一總分掩蓋差異。"
        ),
    }
