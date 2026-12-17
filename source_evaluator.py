"""
新厝邊 AI — Source Evaluator
STEP 10.6.4：來源四項指標評估引擎。

設計原則：
1. 四項評估：來源可信度、議題相關性、證據直接性、資訊時效性。
2. 每項分數必須有評估理由；未知資料不得假裝成已知分數。
3. 任一指標未知時，不產生正式總分；回傳 coverage 與缺漏項目。
4. 議題來源基準分數（source prior）與文章本身評分分開保存，
   不可將網站類型先驗分數冒充文章品質。
5. 本模組不自行瀏覽網頁、不呼叫 GPT API、不宣稱完成事實查證。
6. 未來可由人工審核或有來源依據的 AI 評估器提供 assessment，再交本模組驗證。

"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional

from weight_config import (
    METRIC_LABELS,
    METRIC_WEIGHTS,
    calculate_source_score,
    get_topic_source_priors,
)


METRIC_KEYS = tuple(METRIC_WEIGHTS.keys())


def _validate_metric_assessment(
    metric_key: str,
    assessment: Any,
) -> Dict[str, Any]:
    """驗證單一指標；score=None 代表未知，不會自動補分。"""
    if not isinstance(assessment, Mapping):
        raise ValueError(f"{metric_key} 評估必須是 mapping")

    score = assessment.get("score")
    reason = assessment.get("reason", "")
    evidence = assessment.get("evidence", "")

    if score is not None:
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise ValueError(f"{metric_key} 分數必須是 0–100 數字或 None")
        if not 0 <= score <= 100:
            raise ValueError(f"{metric_key} 分數必須介於 0 與 100")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{metric_key} 有分數時必須提供評估理由")
        if not isinstance(evidence, str):
            raise ValueError(f"{metric_key} evidence 必須是字串")
        return {
            "score": float(score),
            "reason": reason.strip(),
            "evidence": evidence.strip(),
            "status": "assessed",
        }

    if reason is not None and not isinstance(reason, str):
        raise ValueError(f"{metric_key} 未知原因必須是字串")
    if evidence is not None and not isinstance(evidence, str):
        raise ValueError(f"{metric_key} evidence 必須是字串")

    return {
        "score": None,
        "reason": (reason or "目前缺乏足夠資料，無法可靠評估。").strip(),
        "evidence": (evidence or "").strip(),
        "status": "unknown",
    }


def evaluate_source(
    *,
    source: Mapping[str, Any],
    topic_id: str,
    assessments: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    """
    驗證一筆來源的四項評估並計算總分。

    source 建議包含 title、url、publisher、published_at。
    assessments 必須提供四個指標；每項格式：
      {"score": 90, "reason": "...", "evidence": "..."}
    未知時：
      {"score": None, "reason": "找不到發布日期", "evidence": ""}

    只有四項分數全部已知時才產生 overall_score。
    """
    if not isinstance(source, Mapping):
        raise ValueError("source 必須是 mapping")
    if not isinstance(topic_id, str) or not topic_id.strip():
        raise ValueError("topic_id 不可為空")
    if not isinstance(assessments, Mapping):
        raise ValueError("assessments 必須是 mapping")

    missing_keys = set(METRIC_KEYS) - set(assessments)
    extra_keys = set(assessments) - set(METRIC_KEYS)
    if missing_keys:
        raise ValueError(f"缺少評估指標：{', '.join(sorted(missing_keys))}")
    if extra_keys:
        raise ValueError(f"包含未知評估指標：{', '.join(sorted(extra_keys))}")

    metric_results = {}
    known_scores = {}
    unknown_metrics = []

    for key in METRIC_KEYS:
        item = _validate_metric_assessment(key, assessments[key])
        metric_results[key] = {
            "label": METRIC_LABELS[key],
            **item,
            "weight": METRIC_WEIGHTS[key],
        }
        if item["score"] is None:
            unknown_metrics.append(key)
        else:
            known_scores[key] = item["score"]

    all_known = not unknown_metrics
    overall_score = (
        calculate_source_score(known_scores)
        if all_known else None
    )

    # 來源類型基準分數僅作為議題下的檢索先驗，不混入文章評分。
    source_type = source.get("category", "unknown")
    topic_priors = get_topic_source_priors(topic_id)
    source_prior = topic_priors.get(source_type)

    return {
        "source": {
            "title": str(source.get("title") or source.get("url") or "未命名來源"),
            "url": str(source.get("url") or ""),
            "publisher": str(source.get("publisher") or ""),
            "published_at": source.get("published_at"),
            "category": source_type,
        },
        "topic_id": topic_id,
        "metrics": metric_results,
        "overall_score": overall_score,
        "score_status": "complete" if all_known else "incomplete",
        "unknown_metrics": unknown_metrics,
        "coverage": round(len(known_scores) / len(METRIC_KEYS), 2),
        "topic_source_prior": source_prior,
        "topic_source_prior_note": (
            "此數值是議題下的來源類型檢索先驗，不是本文品質分數。"
            if source_prior is not None else
            "此來源類型沒有對應的議題先驗分數。"
        ),
        "fact_check_status": "not_verified",
        "warning": (
            "四項評估均有分數；仍不代表文章內容已完成逐條事實查證。"
            if all_known else
            "部分指標未知，因此不提供正式總分。請補充證據或交由人工審核。"
        ),
    }


def evaluate_sources(
    items: Iterable[Mapping[str, Any]],
    *,
    topic_id: str,
) -> List[Dict[str, Any]]:
    """批次評估來源；依正式總分排序，未完成評估者排在後面。"""
    results = []
    for item in items:
        if not isinstance(item, Mapping):
            raise ValueError("每筆來源資料都必須是 mapping")
        results.append(
            evaluate_source(
                source=item.get("source", {}),
                topic_id=topic_id,
                assessments=item.get("assessments", {}),
            )
        )

    results.sort(
        key=lambda result: (
            result["overall_score"] is not None,
            result["overall_score"] if result["overall_score"] is not None else -1,
        ),
        reverse=True,
    )
    return results


def build_assessment_template() -> Dict[str, Dict[str, Any]]:
    """產生空白評估表；四項預設皆未知，不預設任何分數。"""
    return {
        key: {
            "score": None,
            "reason": "尚未評估",
            "evidence": "",
        }
        for key in METRIC_KEYS
    }
