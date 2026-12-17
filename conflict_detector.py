"""
新厝邊 AI — Conflict Detector v0.1

用途：
- 比較已整理好的「來源主張」（claims），不是直接判定文章真假。
- 區分明確矛盾、可能矛盾、適用情境不同與證據不足。
- 保留來源、引用及權重，供管理者人工審核。

重要限制：
1. 本模組不自行讀取網頁，也不會驗證文章原文。
2. 呼叫端必須先從搜尋結果或人工審核資料建立 claims。
3. 來源權重是檢索優先級，不代表該篇內容必然正確。
4. 欄位不足時採保守判斷，不把差異直接標成矛盾。
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple
import re


# --------------------------------------------------
# 1. 欄位與文字處理
# --------------------------------------------------

REQUIRED_FIELDS = ("claim", "source_title", "source_url")


def _clean_text(value: Any) -> str:
    """將值轉成乾淨字串；None 轉成空字串。"""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _normalise(value: Any) -> str:
    """基本文字正規化。只做空白及大小寫處理，不做語意推論。"""
    return _clean_text(value).casefold()


def _same_or_missing(a: Any, b: Any) -> bool:
    """兩值相同，或至少一方未提供。"""
    left, right = _normalise(a), _normalise(b)
    return not left or not right or left == right


def _valid_claim(claim: Dict[str, Any]) -> bool:
    return (
        isinstance(claim, dict)
        and all(_clean_text(claim.get(field)) for field in REQUIRED_FIELDS)
    )


def _source_weight(claim: Dict[str, Any]) -> int:
    try:
        return int(claim.get("source_weight", 0))
    except (TypeError, ValueError):
        return 0


def _source_summary(claim: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "title": _clean_text(claim.get("source_title")),
        "url": _clean_text(claim.get("source_url")),
        "category": _clean_text(claim.get("source_category")) or "unknown",
        "weight": _source_weight(claim),
        "published_at": _clean_text(claim.get("published_at")),
    }


# --------------------------------------------------
# 2. 比較適用情境
# --------------------------------------------------

def _context_difference(a: Dict[str, Any], b: Dict[str, Any]) -> Optional[str]:
    """
    回傳情境不同的原因。
    只有雙方都明確提供且值不同時，才視為可辨識的情境差異。
    """
    context_fields = (
        ("subject", "適用對象不同"),
        ("condition", "適用條件不同"),
        ("jurisdiction", "適用地區不同"),
        ("valid_period", "適用期間不同"),
    )

    for field, reason in context_fields:
        left = _normalise(a.get(field))
        right = _normalise(b.get(field))
        if left and right and left != right:
            return reason

    return None


def _same_proposition(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """
    判斷兩筆主張是否在同一比較範圍。
    缺少主題或指標時，不會假設兩者相同。
    """
    topic_a = _normalise(a.get("topic"))
    topic_b = _normalise(b.get("topic"))
    if not topic_a or not topic_b or topic_a != topic_b:
        return False

    metric_a = _normalise(a.get("metric"))
    metric_b = _normalise(b.get("metric"))

    # 如果兩邊都有 metric，必須相同。
    if metric_a and metric_b and metric_a != metric_b:
        return False

    return True


# --------------------------------------------------
# 3. 明確矛盾檢查
# --------------------------------------------------

def _explicit_polarity_conflict(
    a: Dict[str, Any],
    b: Dict[str, Any],
) -> bool:
    """
    polarity 僅接受明確標註的 positive / negative。
    例如同一適用條件下「需要六個月」與「不需要六個月」。
    """
    polarity_a = _normalise(a.get("polarity"))
    polarity_b = _normalise(b.get("polarity"))

    valid = {"positive", "negative"}
    return (
        polarity_a in valid
        and polarity_b in valid
        and polarity_a != polarity_b
    )


def _explicit_value_conflict(
    a: Dict[str, Any],
    b: Dict[str, Any],
) -> bool:
    """
    只有雙方都有相同 metric、數值及相同單位時，
    且數值不同，才標示數值差異。
    """
    metric_a = _normalise(a.get("metric"))
    metric_b = _normalise(b.get("metric"))
    unit_a = _normalise(a.get("unit"))
    unit_b = _normalise(b.get("unit"))

    if not metric_a or metric_a != metric_b:
        return False

    if not unit_a or not unit_b or unit_a != unit_b:
        return False

    value_a = a.get("value")
    value_b = b.get("value")

    if value_a is None or value_b is None:
        return False

    try:
        return float(value_a) != float(value_b)
    except (TypeError, ValueError):
        return _normalise(value_a) != _normalise(value_b)


def _has_temporal_mismatch(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """不同版本日期可能解釋規定差異；只在雙方日期都有提供時判斷。"""
    date_a = _normalise(a.get("valid_period"))
    date_b = _normalise(b.get("valid_period"))
    return bool(date_a and date_b and date_a != date_b)


# --------------------------------------------------
# 4. 單組主張分析
# --------------------------------------------------

def compare_claims(
    claim_a: Dict[str, Any],
    claim_b: Dict[str, Any],
) -> Dict[str, Any]:
    """
    比較兩筆主張。

    status:
      - contradiction: 明確矛盾（需人工確認原文）
      - different_context: 適用情境不同
      - possible_conflict: 可能存在差異，證據不足以定論
      - insufficient_information: 欄位不足或無法比較
      - consistent_or_unrelated: 未發現明確矛盾
    """
    if not _valid_claim(claim_a) or not _valid_claim(claim_b):
        return {
            "status": "insufficient_information",
            "label": "資料不足",
            "reason": "至少一筆主張缺少 claim、source_title 或 source_url。",
            "claims": [claim_a, claim_b],
        }

    source_a = _source_summary(claim_a)
    source_b = _source_summary(claim_b)

    if source_a["url"] == source_b["url"]:
        return {
            "status": "insufficient_information",
            "label": "同一來源",
            "reason": "兩筆主張來自同一網址，不能當作獨立來源交叉驗證。",
            "claims": [claim_a, claim_b],
            "sources": [source_a, source_b],
        }

    context_reason = _context_difference(claim_a, claim_b)
    if context_reason:
        return {
            "status": "different_context",
            "label": "適用情境不同",
            "reason": context_reason,
            "claims": [claim_a, claim_b],
            "sources": [source_a, source_b],
        }

    if not _same_proposition(claim_a, claim_b):
        return {
            "status": "insufficient_information",
            "label": "無法直接比較",
            "reason": (
                "兩筆主張缺少相同主題或指標，"
                "目前不能判定它們是否在回答同一問題。"
            ),
            "claims": [claim_a, claim_b],
            "sources": [source_a, source_b],
        }

    # 兩邊都提供有效期間且期間不同：先標示期間差異。
    if _has_temporal_mismatch(claim_a, claim_b):
        return {
            "status": "different_context",
            "label": "適用期間不同",
            "reason": "兩筆主張標示的適用期間不同，可能反映規定或資料版本變動。",
            "claims": [claim_a, claim_b],
            "sources": [source_a, source_b],
        }

    if _explicit_polarity_conflict(claim_a, claim_b):
        reason = (
            "兩筆主張的主題與適用情境相同，"
            "但明確標註的肯定／否定方向相反。"
        )
        status = "contradiction"
        label = "明確矛盾，待人工核對"
    elif _explicit_value_conflict(claim_a, claim_b):
        reason = (
            "兩筆主張的指標與單位相同，但提供不同數值；"
            "需核對統計期間、定義及原始資料。"
        )
        status = "possible_conflict"
        label = "數值不一致，待人工核對"
    else:
        reason = (
            "目前沒有足夠的結構化資訊證明兩筆主張互相矛盾。"
            "請比對原文、上下文及適用條件。"
        )
        status = "consistent_or_unrelated"
        label = "未發現明確矛盾"

    return {
        "status": status,
        "label": label,
        "reason": reason,
        "claims": [claim_a, claim_b],
        "sources": [source_a, source_b],
        "review_required": status in {
            "contradiction",
            "possible_conflict",
            "insufficient_information",
        },
        "priority_order": sorted(
            [source_a, source_b],
            key=lambda item: item["weight"],
            reverse=True,
        ),
        "warning": (
            "來源權重只表示檢索優先級，不足以單獨決定哪個主張正確。"
        ),
    }


# --------------------------------------------------
# 5. 批次衝突分析
# --------------------------------------------------

def detect_conflicts(claims: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """
    比較所有主張組合，回傳各類結果及統計。
    建議 claims 數量先控制在 30 筆以內，避免組合數過多。
    """
    claim_list = [
        item for item in (claims or [])
        if isinstance(item, dict)
    ]

    findings: List[Dict[str, Any]] = []

    for index in range(len(claim_list)):
        for other_index in range(index + 1, len(claim_list)):
            result = compare_claims(
                claim_list[index],
                claim_list[other_index],
            )

            if result["status"] != "consistent_or_unrelated":
                result["claim_indices"] = [index, other_index]
                findings.append(result)

    counts = {
        "contradiction": 0,
        "different_context": 0,
        "possible_conflict": 0,
        "insufficient_information": 0,
    }

    for finding in findings:
        status = finding["status"]
        if status in counts:
            counts[status] += 1

    return {
        "total_claims": len(claim_list),
        "total_comparisons": (
            len(claim_list) * (len(claim_list) - 1) // 2
        ),
        "total_findings": len(findings),
        "summary": counts,
        "findings": findings,
        "review_required": any(
            item.get("review_required", False)
            for item in findings
        ),
        "notice": (
            "本報告是規則式初步比對，不是事實裁決。"
            "所有明確矛盾及可能衝突都應回到原始資料人工核對。"
        ),
    }


# --------------------------------------------------
# 6. 產生可讀報告
# --------------------------------------------------

def format_conflict_report(report: Dict[str, Any]) -> str:
    lines = [
        "# 新厝邊 AI｜來源差異與衝突檢查",
        "",
        f"- 主張數量：{report.get('total_claims', 0)}",
        f"- 比較組數：{report.get('total_comparisons', 0)}",
        f"- 發現項目：{report.get('total_findings', 0)}",
        "",
        "## 分析結果",
    ]

    findings = report.get("findings") or []
    if not findings:
        lines.append("目前沒有發現需要標示的差異；這不代表所有內容均已核實。")

    for number, item in enumerate(findings, 1):
        lines.extend([
            "",
            f"### {number}. {item.get('label', '未分類')}",
            f"狀態：{item.get('status', '')}",
            f"原因：{item.get('reason', '')}",
        ])

        for claim, source in zip(
            item.get("claims") or [],
            item.get("sources") or [],
        ):
            lines.extend([
                "",
                f"- 主張：{_clean_text(claim.get('claim'))}",
                f"- 來源：{source.get('title')}",
                f"- 類別／權重：{source.get('category')}／{source.get('weight')}",
                f"- 網址：{source.get('url')}",
            ])

    lines.extend([
        "",
        "## 人工審核提醒",
        report.get(
            "notice",
            "請核對原始資料、發布日期、適用對象及上下文。",
        ),
    ])

    return "\n".join(lines)
