"""
新厝邊 AI — Integrated Search Pipeline v0.5
STEP 11：整合 STEP 10.5 與 STEP 10.6 的議題分類、來源排序、
四指標評估狀態及來源登錄。

設計限制：
- 議題分類只決定搜尋策略，不代表內容已查證。
- 多議題來源先驗分開保存；整體排序分數取各相關議題先驗的最大值，
  並以主要議題分數作為同分時的次排序，不將不同議題分數相加。
- 未提供四項評估證據時，評估狀態維持 incomplete，不虛構分數。
- 新網域一律 pending；AI 建議不會自動核准。
- 來源權重是檢索優先級，不是真實性機率。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, Optional
import os

from topic_classifier import classify_topic, get_search_strategy
from weight_config import get_topic_source_priors
from source_manager import (
    classify_source,
    deduplicate_sources,
    canonicalize_url,
    CATEGORY_LABELS,
)
from source_evaluator import build_assessment_template, evaluate_source
from source_registry import SourceRegistry
from sqlite_source_registry import SQLiteSourceRegistry


CATEGORY_TO_SOURCE_TYPE = {
    "official_law": "legal_primary",
    "official_agency": "official",
    "official_court": "official",
    "official_news": "official",
    "quality_media": "quality_media",
    "academic": "academic",
    "general_media": "general_media",
    "unknown": "unknown",
    "blocked": "unknown",
    "invalid": "unknown",
}


def _category_to_prior_type(category: str) -> str:
    return CATEGORY_TO_SOURCE_TYPE.get(category, "unknown")


def _topic_weight_for_category(category: str, topic_id: str) -> float:
    prior_type = _category_to_prior_type(category)
    priors = get_topic_source_priors(topic_id)
    return float(priors.get(prior_type, priors.get("unknown", 25)))


def _registry_for_call(registry: Optional[SourceRegistry] = None) -> SourceRegistry:
    if registry is not None:
        return registry
    path = os.getenv("NEW_NEIGHBOR_DB_PATH")
    if path:
        return SQLiteSourceRegistry(path)
    # 與 app.py 共用 SQLite；公開部署時請將此路徑指向持久化磁碟。
    return SQLiteSourceRegistry(str(Path(__file__).resolve().parent / "data" / "new_neighbor.db"))


def integrate_sources(
    sources: Iterable[Dict[str, Any]],
    *,
    query: str,
    classification: Dict[str, Any],
    registry: Optional[SourceRegistry] = None,
    discovered_by: str = "search",
) -> Dict[str, Any]:
    """將搜尋來源接上多議題先驗、既有網域分類及新網域待審核流程。"""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query 不可為空")
    if not isinstance(classification, dict):
        raise ValueError("classification 必須是 dict")

    dedup_result = deduplicate_sources(sources)
    unique_sources = dedup_result["sources"]
    topic_items = classification.get("topics") or []
    topic_ids = [
        item.get("topic_id")
        for item in topic_items
        if isinstance(item, dict) and item.get("topic_id")
    ]
    primary_topic = classification.get("primary_topic")
    if primary_topic not in topic_ids:
        primary_topic = topic_ids[0] if topic_ids else "public_services"

    registry_obj = _registry_for_call(registry)
    ranked = []

    for raw in unique_sources:
        item = dict(raw)
        url = item.get("url") or item.get("source_url") or ""
        domain_info = classify_source(url)
        category = domain_info.get("category", "unknown")
        domain = domain_info.get("domain")

        if category in {"invalid", "blocked"}:
            continue

        # 既有 source_manager 登錄網域維持其原始分類。
        # 未知網域寫入 registry，且只能進入 pending 狀態。
        registry_record = None
        if domain:
            if category == "unknown":
                try:
                    registry_record = registry_obj.discover(
                        url,
                        title=str(item.get("title") or ""),
                        ai_suggestion={
                            "category": "unknown",
                            "topics": topic_ids,
                            "reason": "搜尋結果發現新網域；需由管理者核准正式分類。",
                            "confidence": None,
                        },
                        discovered_by=discovered_by,
                    )
                except (ValueError, OSError):
                    registry_record = None
            else:
                registry_record = registry_obj.get(domain)

        # 管理者正式核准的分類優先於待審建議。
        # SourceRegistry 使用 STEP 10.6 類別；此處轉回來源清單顯示類別。
        if registry_record and registry_record.get("status") == "approved":
            approved_category = registry_record.get("category")
            approved_to_manager = {
                "official": "official_agency",
                "legal_primary": "official_law",
                "academic": "academic",
                "quality_media": "quality_media",
                "general_media": "general_media",
                "unknown": "unknown",
            }
            category = approved_to_manager.get(approved_category, "unknown")
            domain_info["category"] = category
            domain_info["name"] = CATEGORY_LABELS.get(category, category)
            domain_info["verified"] = True
            domain_info["domain_status"] = "reviewed"

        # 多議題分數分開保存，不把各議題的分數相加。
        per_topic = {
            topic_id: _topic_weight_for_category(category, topic_id)
            for topic_id in topic_ids
        }
        if not per_topic:
            per_topic = {"public_services": _topic_weight_for_category(category, "public_services")}

        overall_priority = max(per_topic.values())
        primary_priority = per_topic.get(primary_topic, overall_priority)

        item.update(domain_info)
        item.update({
            "url": canonicalize_url(url) or url,
            "category": category,
            "name": domain_info.get("name", CATEGORY_LABELS.get(category, category)),
            "topic_weights": per_topic,
            "primary_topic_weight": primary_priority,
            "weight": overall_priority,
            "topic_profile": primary_topic,
            "topic_label": next(
                (t.get("topic_name") for t in topic_items if t.get("topic_id") == primary_topic),
                "一般生活資訊",
            ),
            "registry_status": (
                registry_record.get("status")
                if registry_record else
                ("known_registry" if domain_info.get("verified") else "pending")
            ),
            "registry_approved": bool(
                registry_record.get("status") == "approved"
                if registry_record is not None
                else domain_info.get("verified")
            ),
        })

        # 四項文章品質評估沒有實際證據時，一律保持未知，不生成假分數。
        source_type = _category_to_prior_type(category)
        assessment = build_assessment_template()
        try:
            item["quality_evaluation"] = evaluate_source(
                source={
                    "title": item.get("title"),
                    "url": url,
                    "publisher": item.get("publisher", ""),
                    "published_at": item.get("published_at"),
                    "category": source_type,
                },
                topic_id=primary_topic,
                assessments=assessment,
            )
        except (ValueError, KeyError):
            item["quality_evaluation"] = {
                "score_status": "incomplete",
                "overall_score": None,
                "fact_check_status": "not_verified",
                "warning": "尚未取得四項評估證據，未計算文章品質總分。",
            }

        ranked.append(item)

    ranked.sort(
        key=lambda x: (
            x.get("weight", 0),
            x.get("primary_topic_weight", 0),
            bool(x.get("registry_approved")),
        ),
        reverse=True,
    )

    summary = {
        "total": len(ranked),
        "official": sum(x["category"] in {"official_law", "official_agency", "official_court", "official_news"} for x in ranked),
        "official_law": sum(x["category"] == "official_law" for x in ranked),
        "official_agency": sum(x["category"] == "official_agency" for x in ranked),
        "official_court": sum(x["category"] == "official_court" for x in ranked),
        "official_news": sum(x["category"] == "official_news" for x in ranked),
        "quality_media": sum(x["category"] == "quality_media" for x in ranked),
        "academic": sum(x["category"] == "academic" for x in ranked),
        "general_media": sum(x["category"] == "general_media" for x in ranked),
        "unknown": sum(x["category"] == "unknown" for x in ranked),
        "pending_review": sum(x.get("registry_status") == "pending" for x in ranked),
        "duplicate_count": dedup_result["duplicate_count"],
        "original_count": dedup_result["original_count"],
    }

    return {
        "sources": ranked,
        "summary": summary,
        "primary_topic": primary_topic,
        "topic_ids": topic_ids,
        "needs_review": bool(classification.get("needs_review", False)),
        "classification": classification,
    }


def classify_and_build_strategy(
    query: str,
    *,
    client: Any = None,
    use_ai: bool = True,
    model: str = "gpt-4.1-mini",
) -> Dict[str, Any]:
    """先分類，再產生搜尋策略；AI 失敗時由 topic_classifier 自動備援。"""
    classification = classify_topic(
        query,
        client=client,
        use_ai=use_ai and client is not None,
        model=model,
        fallback=True,
    )
    return {
        "classification": classification,
        "strategy": get_search_strategy(classification),
    }
