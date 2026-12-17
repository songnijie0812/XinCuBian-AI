"""
新厝邊 AI — Weight Configuration
STEP 10.6.2：四項評估指標與議題別來源基準分數。

重要區分：
- METRIC_WEIGHTS：四項評估指標的計算比重，總和必須為 1。
- TOPIC_SOURCE_PRIORS：各議題下，不同來源類型的「初始排序基準」。
- calculate_source_score()：以單篇來源的四項評估分數計算結果。
- 本模組不呼叫 GPT API、不自行驗證網站，也不把網域類型當成文章品質證明。

各項 0–100 分必須由有依據的評估流程提供；本模組只負責設定驗證與計算。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Mapping, Optional


METRIC_WEIGHTS: Dict[str, float] = {
    "credibility": 0.35,       # 來源可信度
    "relevance": 0.30,         # 議題相關性
    "evidence_directness": 0.20,  # 證據直接性
    "freshness": 0.15,         # 資訊時效性
}

METRIC_LABELS = {
    "credibility": "來源可信度",
    "relevance": "議題相關性",
    "evidence_directness": "證據直接性",
    "freshness": "資訊時效性",
}

# 來源類型代碼須與 source_manager.py 的分類結果對應。
SOURCE_TYPES = (
    "official",
    "legal_primary",
    "academic",
    "quality_media",
    "general_media",
    "unknown",
)

# 各數值是第一版「議題別來源類型先驗分數」，不是單篇文章最終分數。
# 最終分數仍須使用四項指標獨立計算。
TOPIC_SOURCE_PRIORS: Dict[str, Dict[str, float]] = {
    "health": {
        "official": 100, "legal_primary": 97, "academic": 88,
        "quality_media": 76, "general_media": 54, "unknown": 25,
    },
    "law_residency": {
        "official": 96, "legal_primary": 100, "academic": 88,
        "quality_media": 70, "general_media": 52, "unknown": 25,
    },
    "employment": {
        "official": 98, "legal_primary": 97, "academic": 90,
        "quality_media": 88, "general_media": 60, "unknown": 25,
    },
    "education_family": {
        "official": 100, "legal_primary": 96, "academic": 90,
        "quality_media": 82, "general_media": 58, "unknown": 25,
    },
    "daily_community": {
        "official": 94, "legal_primary": 90, "academic": 84,
        "quality_media": 90, "general_media": 65, "unknown": 25,
    },
    "society_culture": {
        "official": 86, "legal_primary": 82, "academic": 94,
        "quality_media": 100, "general_media": 72, "unknown": 25,
    },
    "finance_welfare": {
        "official": 100, "legal_primary": 98, "academic": 90,
        "quality_media": 78, "general_media": 55, "unknown": 25,
    },
    "public_services": {
        "official": 100, "legal_primary": 96, "academic": 84,
        "quality_media": 78, "general_media": 55, "unknown": 25,
    },
}

DEFAULT_SOURCE_PRIORS = {
    "official": 95,
    "legal_primary": 95,
    "academic": 85,
    "quality_media": 80,
    "general_media": 60,
    "unknown": 25,
}


def get_metric_weights() -> Dict[str, float]:
    """取得四項評估指標比重副本。"""
    return deepcopy(METRIC_WEIGHTS)


def get_topic_source_priors(topic_id: str) -> Dict[str, float]:
    """取得指定議題的來源類型基準分數；自訂議題使用預設基準。"""
    if topic_id in TOPIC_SOURCE_PRIORS:
        return deepcopy(TOPIC_SOURCE_PRIORS[topic_id])
    return deepcopy(DEFAULT_SOURCE_PRIORS)


def validate_metric_weights(
    weights: Optional[Mapping[str, float]] = None,
    *,
    tolerance: float = 1e-9,
) -> list[str]:
    """檢查指標名稱、數值範圍與總和；有效時回傳空清單。"""
    candidate = METRIC_WEIGHTS if weights is None else weights
    errors = []

    if not isinstance(candidate, Mapping):
        return ["指標權重必須是 mapping"]

    required = set(METRIC_WEIGHTS)
    actual = set(candidate)

    missing = required - actual
    extra = actual - required
    if missing:
        errors.append(f"缺少指標：{', '.join(sorted(missing))}")
    if extra:
        errors.append(f"包含未知指標：{', '.join(sorted(extra))}")

    total = 0.0
    for key in required & actual:
        value = candidate[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{key} 必須是數字")
            continue
        if value < 0 or value > 1:
            errors.append(f"{key} 必須介於 0 與 1")
            continue
        total += float(value)

    if not errors and abs(total - 1.0) > tolerance:
        errors.append(f"四項指標權重總和必須為 1，目前為 {total:.6f}")

    return errors


def set_metric_weights(
    new_weights: Mapping[str, float],
    *,
    config: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """
    更新指標比重。預設更新模組設定；傳入 config 可更新暫存設定。
    正式持久化應由管理者介面寫入設定檔或資料庫。
    """
    errors = validate_metric_weights(new_weights)
    if errors:
        raise ValueError("; ".join(errors))

    target = METRIC_WEIGHTS if config is None else config
    target.clear()
    target.update({key: float(new_weights[key]) for key in METRIC_WEIGHTS})
    return deepcopy(target)


def validate_topic_source_priors(
    priors: Mapping[str, float],
) -> list[str]:
    """檢查來源類型基準分數是否完整且介於 0–100。"""
    errors = []
    if not isinstance(priors, Mapping):
        return ["來源基準分數必須是 mapping"]

    missing = set(SOURCE_TYPES) - set(priors)
    extra = set(priors) - set(SOURCE_TYPES)
    if missing:
        errors.append(f"缺少來源類型：{', '.join(sorted(missing))}")
    if extra:
        errors.append(f"未知來源類型：{', '.join(sorted(extra))}")

    for key, value in priors.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{key} 必須是數字")
        elif value < 0 or value > 100:
            errors.append(f"{key} 必須介於 0 與 100")

    return errors


def set_topic_source_priors(
    topic_id: str,
    priors: Mapping[str, float],
    *,
    config: Optional[Dict[str, Dict[str, float]]] = None,
) -> Dict[str, float]:
    """設定單一議題的來源類型基準分數。"""
    if not isinstance(topic_id, str) or not topic_id.strip():
        raise ValueError("topic_id 不可為空")

    errors = validate_topic_source_priors(priors)
    if errors:
        raise ValueError("; ".join(errors))

    target = TOPIC_SOURCE_PRIORS if config is None else config
    normalized = {key: float(priors[key]) for key in SOURCE_TYPES}
    target[topic_id] = normalized
    return deepcopy(normalized)


def calculate_source_score(
    scores: Mapping[str, float],
    *,
    metric_weights: Optional[Mapping[str, float]] = None,
) -> float:
    """
    計算單篇來源的四指標加權分數，回傳 0–100。
    scores 必須明確提供四項評估值；不會自動猜測或補分。
    """
    weights = METRIC_WEIGHTS if metric_weights is None else metric_weights

    weight_errors = validate_metric_weights(weights)
    if weight_errors:
        raise ValueError("; ".join(weight_errors))

    if not isinstance(scores, Mapping):
        raise ValueError("scores 必須是 mapping")

    required = set(METRIC_WEIGHTS)
    missing = required - set(scores)
    extra = set(scores) - required
    if missing:
        raise ValueError(f"缺少評估項目：{', '.join(sorted(missing))}")
    if extra:
        raise ValueError(f"包含未知評估項目：{', '.join(sorted(extra))}")

    total = 0.0
    for key in METRIC_WEIGHTS:
        value = scores[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} 必須是數字")
        if value < 0 or value > 100:
            raise ValueError(f"{key} 必須介於 0 與 100")
        total += float(value) * float(weights[key])

    return round(total, 2)


def get_weight_config() -> Dict[str, Any]:
    """輸出完整設定副本，供管理者介面檢視。"""
    return {
        "metric_weights": get_metric_weights(),
        "topic_source_priors": deepcopy(TOPIC_SOURCE_PRIORS),
        "default_source_priors": deepcopy(DEFAULT_SOURCE_PRIORS),
        "metric_labels": deepcopy(METRIC_LABELS),
        "source_types": list(SOURCE_TYPES),
    }
