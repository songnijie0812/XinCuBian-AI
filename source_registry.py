"""
新厝邊 AI — Source Registry
STEP 10.6.5：新網站登錄、待審核、核准、拒絕、暫停與審核紀錄。

安全與治理原則：
1. 新發現的網站一律先進入 pending，不會因 AI 建議而自動核准。
2. AI suggestion 只是待審資料；最終分類與核准權限屬於管理者。
3. 只有 approved 網站可被標記為已核准來源；pending/rejected/suspended 不可當作核准來源。
4. 已核准網站的分類或議題權重變更，必須由管理者明確操作並留下理由。
5. 所有狀態變更都寫入 audit_log。
6. 可選擇將登錄資料存成 JSON；不需要 GPT API。
7. 網域登錄不代表每篇文章已完成事實查證。

本模組是第一版本機 registry。正式多人部署時，應改用具權限控管的資料庫及登入系統。
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional
from urllib.parse import urlsplit

from weight_config import SOURCE_TYPES


VALID_STATUSES = {"pending", "approved", "rejected", "suspended"}
VALID_CATEGORIES = set(SOURCE_TYPES)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_domain(url_or_domain: str) -> str:
    """將 URL 或網域正規化成小寫 hostname；只接受 HTTPS URL 或純網域。"""
    if not isinstance(url_or_domain, str) or not url_or_domain.strip():
        raise ValueError("網址或網域不可為空")

    value = url_or_domain.strip()
    if any(ch.isspace() for ch in value):
        raise ValueError("網址不可包含空白")

    candidate = value if "://" in value else "https://" + value
    parsed = urlsplit(candidate)

    if parsed.scheme.lower() != "https":
        raise ValueError("來源登錄只接受 HTTPS 網址")
    if not parsed.hostname:
        raise ValueError("無效的網址或網域")
    if parsed.username or parsed.password:
        raise ValueError("網址不可包含帳號或密碼")

    hostname = parsed.hostname.lower().rstrip(".")
    if len(hostname) > 253 or "." not in hostname:
        raise ValueError("無效的網域名稱")
    if not re.fullmatch(r"[a-z0-9.-]+", hostname):
        raise ValueError("網域包含不支援的字元")
    if any(not label or len(label) > 63 for label in hostname.split(".")):
        raise ValueError("網域格式不正確")

    return hostname


class SourceRegistry:
    """管理來源網域及審核歷程。"""

    def __init__(self, storage_path: Optional[str] = None):
        self.storage_path = Path(storage_path) if storage_path else None
        self.records: Dict[str, Dict[str, Any]] = {}
        self.audit_log = []
        if self.storage_path and self.storage_path.exists():
            self.load()

    def discover(
        self,
        url: str,
        *,
        title: str = "",
        ai_suggestion: Optional[Mapping[str, Any]] = None,
        discovered_by: str = "system",
    ) -> Dict[str, Any]:
        """
        登錄搜尋時發現的網站。
        新網站建立 pending 記錄；重複網域不建立第二筆。
        """
        domain = normalize_domain(url)
        if domain in self.records:
            return deepcopy(self.records[domain])

        suggestion = dict(ai_suggestion or {})
        suggested_category = suggestion.get("category")
        if suggested_category not in VALID_CATEGORIES:
            suggested_category = None

        suggested_topics = suggestion.get("topics", [])
        if not isinstance(suggested_topics, list):
            suggested_topics = []
        suggested_topics = [
            str(topic).strip()
            for topic in suggested_topics
            if isinstance(topic, str) and topic.strip()
        ]

        record = {
            "domain": domain,
            "url": f"https://{domain}/",
            "title": title.strip() if isinstance(title, str) else "",
            "status": "pending",
            "category": None,
            "topic_weights": {},
            "ai_suggestion": {
                "category": suggested_category,
                "topics": suggested_topics,
                "reason": str(suggestion.get("reason") or "")[:500],
                "confidence": self._safe_confidence(suggestion.get("confidence")),
            },
            "created_at": _now(),
            "updated_at": _now(),
            "reviewed_by": None,
            "review_reason": None,
        }
        self.records[domain] = record
        self._audit(
            domain, "discovered", discovered_by,
            "新網站登錄，狀態設為 pending。",
        )
        self._save_if_configured()
        return deepcopy(record)

    @staticmethod
    def _safe_confidence(value: Any) -> Optional[float]:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if not 0 <= value <= 1:
            return None
        return round(float(value), 2)

    def approve(
        self,
        domain_or_url: str,
        *,
        category: str,
        actor: str,
        reason: str,
        topic_weights: Optional[Mapping[str, float]] = None,
    ) -> Dict[str, Any]:
        """管理者核准 pending 網站，並指定正式分類。"""
        domain = normalize_domain(domain_or_url)
        record = self._require_record(domain)
        self._require_actor_reason(actor, reason)

        if record["status"] != "pending":
            raise ValueError("只有 pending 網站可以首次核准")
        if category not in VALID_CATEGORIES:
            raise ValueError(f"不支援的來源分類：{category}")

        clean_weights = self._validate_topic_weights(topic_weights or {})
        record["status"] = "approved"
        record["category"] = category
        record["topic_weights"] = clean_weights
        record["reviewed_by"] = actor.strip()
        record["review_reason"] = reason.strip()
        record["updated_at"] = _now()

        self._audit(
            domain, "approved", actor,
            f"管理者核准來源；分類={category}；理由={reason.strip()}",
        )
        self._save_if_configured()
        return deepcopy(record)

    def reject(
        self,
        domain_or_url: str,
        *,
        actor: str,
        reason: str,
    ) -> Dict[str, Any]:
        """管理者拒絕 pending 網站。"""
        domain = normalize_domain(domain_or_url)
        record = self._require_record(domain)
        self._require_actor_reason(actor, reason)

        if record["status"] != "pending":
            raise ValueError("只有 pending 網站可以拒絕")
        record["status"] = "rejected"
        record["reviewed_by"] = actor.strip()
        record["review_reason"] = reason.strip()
        record["updated_at"] = _now()

        self._audit(domain, "rejected", actor, reason.strip())
        self._save_if_configured()
        return deepcopy(record)

    def suspend(
        self,
        domain_or_url: str,
        *,
        actor: str,
        reason: str,
    ) -> Dict[str, Any]:
        """管理者暫停已核准網站；暫停後不再視為核准來源。"""
        domain = normalize_domain(domain_or_url)
        record = self._require_record(domain)
        self._require_actor_reason(actor, reason)

        if record["status"] != "approved":
            raise ValueError("只有 approved 網站可以暫停")
        record["status"] = "suspended"
        record["reviewed_by"] = actor.strip()
        record["review_reason"] = reason.strip()
        record["updated_at"] = _now()

        self._audit(domain, "suspended", actor, reason.strip())
        self._save_if_configured()
        return deepcopy(record)

    def update_approved_settings(
        self,
        domain_or_url: str,
        *,
        actor: str,
        reason: str,
        category: Optional[str] = None,
        topic_weights: Optional[Mapping[str, float]] = None,
    ) -> Dict[str, Any]:
        """
        管理者明確更新已核准網站分類或議題權重。
        AI suggestion 本身不能呼叫此操作或直接改動正式設定。
        """
        domain = normalize_domain(domain_or_url)
        record = self._require_record(domain)
        self._require_actor_reason(actor, reason)

        if record["status"] != "approved":
            raise ValueError("只有 approved 網站可以更新正式設定")
        if category is not None:
            if category not in VALID_CATEGORIES:
                raise ValueError(f"不支援的來源分類：{category}")
            record["category"] = category
        if topic_weights is not None:
            record["topic_weights"] = self._validate_topic_weights(topic_weights)

        record["reviewed_by"] = actor.strip()
        record["review_reason"] = reason.strip()
        record["updated_at"] = _now()
        self._audit(domain, "settings_updated", actor, reason.strip())
        self._save_if_configured()
        return deepcopy(record)

    def is_approved(self, url_or_domain: str) -> bool:
        """只有狀態為 approved 的登錄網域才回傳 True。"""
        domain = normalize_domain(url_or_domain)
        record = self.records.get(domain)
        return bool(record and record["status"] == "approved")

    def get(self, url_or_domain: str) -> Optional[Dict[str, Any]]:
        domain = normalize_domain(url_or_domain)
        record = self.records.get(domain)
        return deepcopy(record) if record else None

    def list_records(self, *, status: Optional[str] = None) -> list[Dict[str, Any]]:
        if status is not None and status not in VALID_STATUSES:
            raise ValueError(f"未知狀態：{status}")
        records = [
            deepcopy(item)
            for item in self.records.values()
            if status is None or item["status"] == status
        ]
        return sorted(records, key=lambda item: item["domain"])

    def get_audit_log(self, domain_or_url: Optional[str] = None) -> list[Dict[str, Any]]:
        if domain_or_url is None:
            return deepcopy(self.audit_log)
        domain = normalize_domain(domain_or_url)
        return deepcopy([
            item for item in self.audit_log if item["domain"] == domain
        ])

    def save(self, path: Optional[str] = None) -> None:
        """以暫存檔 + replace 寫入 JSON，避免直接覆寫造成半份檔案。"""
        target = Path(path) if path else self.storage_path
        if target is None:
            raise ValueError("尚未設定 storage_path，請提供儲存路徑")
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "records": self.records,
            "audit_log": self.audit_log,
        }
        fd, temp_name = tempfile.mkstemp(
            prefix=target.name + ".", suffix=".tmp", dir=str(target.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(payload, file, ensure_ascii=False, indent=2)
            os.replace(temp_name, target)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def load(self, path: Optional[str] = None) -> None:
        target = Path(path) if path else self.storage_path
        if target is None or not target.exists():
            raise FileNotFoundError("找不到來源登錄資料檔")
        with target.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        if payload.get("version") != 1:
            raise ValueError("不支援的來源登錄資料版本")

        records = payload.get("records", {})
        audit_log = payload.get("audit_log", [])
        if not isinstance(records, dict) or not isinstance(audit_log, list):
            raise ValueError("來源登錄資料格式錯誤")

        # 載入時重新驗證網域及狀態，避免損壞或手動修改的資料進入系統。
        clean_records = {}
        for domain, record in records.items():
            normalized = normalize_domain(domain)
            if not isinstance(record, dict) or record.get("status") not in VALID_STATUSES:
                raise ValueError(f"來源記錄格式錯誤：{domain}")
            if record.get("domain") != normalized:
                raise ValueError(f"來源記錄網域不一致：{domain}")
            if record.get("category") is not None and record["category"] not in VALID_CATEGORIES:
                raise ValueError(f"來源分類不合法：{domain}")
            clean_records[normalized] = record

        self.records = clean_records
        self.audit_log = audit_log

    def _require_record(self, domain: str) -> Dict[str, Any]:
        if domain not in self.records:
            raise KeyError(f"來源尚未登錄：{domain}")
        return self.records[domain]

    @staticmethod
    def _require_actor_reason(actor: str, reason: str) -> None:
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("必須提供管理者識別名稱")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("必須填寫審核或修改理由")

    @staticmethod
    def _validate_topic_weights(weights: Mapping[str, float]) -> Dict[str, float]:
        if not isinstance(weights, Mapping):
            raise ValueError("topic_weights 必須是 mapping")
        clean = {}
        for topic_id, value in weights.items():
            if not isinstance(topic_id, str) or not topic_id.strip():
                raise ValueError("議題 ID 不可為空")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{topic_id} 權重必須是數字")
            if not 0 <= value <= 100:
                raise ValueError(f"{topic_id} 權重必須介於 0 與 100")
            clean[topic_id] = float(value)
        return clean

    def _audit(self, domain: str, action: str, actor: str, reason: str) -> None:
        self.audit_log.append({
            "domain": domain,
            "action": action,
            "actor": actor,
            "reason": reason,
            "timestamp": _now(),
        })

    def _save_if_configured(self) -> None:
        if self.storage_path is not None:
            self.save()
