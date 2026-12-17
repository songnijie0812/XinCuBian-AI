"""
新厝邊 AI — SQLite Source Registry
以 SQLite 儲存來源網域、審核狀態與 audit log。
保留 SourceRegistry 的主要呼叫介面，供搜尋管線與 Streamlit 管理頁共用。
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from source_registry import (
    SourceRegistry,
    normalize_domain,
    VALID_STATUSES,
    VALID_CATEGORIES,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SQLiteSourceRegistry(SourceRegistry):
    def __init__(self, storage_path: Optional[str] = None):
        # 只沿用父類別的純驗證 helper；資料實際存取全部由 SQLite 負責。
        self.storage_path = None
        self.records = {}
        self.audit_log = []
        default_path = Path(__file__).resolve().parent / "data" / "new_neighbor.db"
        self.db_path = Path(storage_path or os.getenv("NEW_NEIGHBOR_DB_PATH") or default_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS source_registry (
                    domain TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','suspended')),
                    category TEXT,
                    topic_weights_json TEXT NOT NULL DEFAULT '{}',
                    ai_suggestion_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    reviewed_by TEXT,
                    review_reason TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS source_registry_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    domain TEXT NOT NULL,
                    action TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_source_registry_status
                ON source_registry(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_source_registry_audit_domain
                ON source_registry_audit(domain, id)
            """)

    @staticmethod
    def _decode_record(row):
        if row is None:
            return None
        item = dict(row)
        item["topic_weights"] = json.loads(item.pop("topic_weights_json") or "{}")
        item["ai_suggestion"] = json.loads(item.pop("ai_suggestion_json") or "{}")
        return item

    def _audit_sql(self, conn, domain, action, actor, reason):
        conn.execute(
            """INSERT INTO source_registry_audit
               (domain, action, actor, reason, timestamp)
               VALUES (?, ?, ?, ?, ?)""",
            (domain, action, actor, reason, _now()),
        )

    def discover(
        self,
        url: str,
        *,
        title: str = "",
        ai_suggestion: Optional[Mapping[str, Any]] = None,
        discovered_by: str = "system",
    ) -> Dict[str, Any]:
        domain = normalize_domain(url)
        suggestion = dict(ai_suggestion or {})
        suggested_category = suggestion.get("category")
        if suggested_category not in VALID_CATEGORIES:
            suggested_category = None
        topics = suggestion.get("topics", [])
        if not isinstance(topics, list):
            topics = []
        topics = [str(x).strip() for x in topics if isinstance(x, str) and x.strip()]
        suggestion_clean = {
            "category": suggested_category,
            "topics": topics,
            "reason": str(suggestion.get("reason") or "")[:500],
            "confidence": self._safe_confidence(suggestion.get("confidence")),
        }
        now = _now()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM source_registry WHERE domain=?", (domain,)
            ).fetchone()
            if existing:
                return self._decode_record(existing)
            conn.execute(
                """INSERT INTO source_registry
                   (domain,url,title,status,category,topic_weights_json,
                    ai_suggestion_json,created_at,updated_at,reviewed_by,review_reason)
                   VALUES (?,?,?,'pending',NULL,'{}',?,?,?,NULL,NULL)""",
                (
                    domain, f"https://{domain}/",
                    title.strip() if isinstance(title, str) else "",
                    json.dumps(suggestion_clean, ensure_ascii=False),
                    now, now,
                ),
            )
            self._audit_sql(
                conn, domain, "discovered", discovered_by,
                "新網站登錄，狀態設為 pending。",
            )
            row = conn.execute(
                "SELECT * FROM source_registry WHERE domain=?", (domain,)
            ).fetchone()
            return self._decode_record(row)

    def get(self, url_or_domain: str) -> Optional[Dict[str, Any]]:
        domain = normalize_domain(url_or_domain)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM source_registry WHERE domain=?", (domain,)
            ).fetchone()
            return self._decode_record(row)

    def list_records(self, *, status: Optional[str] = None) -> list[Dict[str, Any]]:
        if status is not None and status not in VALID_STATUSES:
            raise ValueError(f"未知狀態：{status}")
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM source_registry WHERE status=? ORDER BY domain",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM source_registry ORDER BY domain"
                ).fetchall()
            return [self._decode_record(row) for row in rows]

    def approve(
        self,
        domain_or_url: str,
        *,
        category: str,
        actor: str,
        reason: str,
        topic_weights: Optional[Mapping[str, float]] = None,
    ) -> Dict[str, Any]:
        domain = normalize_domain(domain_or_url)
        self._require_actor_reason(actor, reason)
        if category not in VALID_CATEGORIES:
            raise ValueError(f"不支援的來源分類：{category}")
        clean_weights = self._validate_topic_weights(topic_weights or {})
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT status FROM source_registry WHERE domain=?", (domain,)
            ).fetchone()
            if row is None:
                raise ValueError(f"找不到來源：{domain}")
            if row["status"] != "pending":
                raise ValueError("只有 pending 網站可以首次核准")
            now = _now()
            conn.execute(
                """UPDATE source_registry SET status='approved',category=?,
                   topic_weights_json=?,reviewed_by=?,review_reason=?,updated_at=?
                   WHERE domain=?""",
                (
                    category, json.dumps(clean_weights, ensure_ascii=False),
                    actor.strip(), reason.strip(), now, domain,
                ),
            )
            self._audit_sql(
                conn, domain, "approved", actor,
                f"管理者核准來源；分類={category}；理由={reason.strip()}",
            )
            return self._decode_record(conn.execute(
                "SELECT * FROM source_registry WHERE domain=?", (domain,)
            ).fetchone())

    def reject(self, domain_or_url: str, *, actor: str, reason: str) -> Dict[str, Any]:
        domain = normalize_domain(domain_or_url)
        self._require_actor_reason(actor, reason)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT status FROM source_registry WHERE domain=?", (domain,)
            ).fetchone()
            if row is None:
                raise ValueError(f"找不到來源：{domain}")
            if row["status"] != "pending":
                raise ValueError("只有 pending 網站可以拒絕")
            now = _now()
            conn.execute(
                """UPDATE source_registry SET status='rejected',reviewed_by=?,
                   review_reason=?,updated_at=? WHERE domain=?""",
                (actor.strip(), reason.strip(), now, domain),
            )
            self._audit_sql(conn, domain, "rejected", actor, reason.strip())
            return self._decode_record(conn.execute(
                "SELECT * FROM source_registry WHERE domain=?", (domain,)
            ).fetchone())

    def suspend(self, domain_or_url: str, *, actor: str, reason: str) -> Dict[str, Any]:
        domain = normalize_domain(domain_or_url)
        self._require_actor_reason(actor, reason)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT status FROM source_registry WHERE domain=?", (domain,)
            ).fetchone()
            if row is None:
                raise ValueError(f"找不到來源：{domain}")
            if row["status"] != "approved":
                raise ValueError("只有 approved 網站可以暫停")
            now = _now()
            conn.execute(
                """UPDATE source_registry SET status='suspended',reviewed_by=?,
                   review_reason=?,updated_at=? WHERE domain=?""",
                (actor.strip(), reason.strip(), now, domain),
            )
            self._audit_sql(conn, domain, "suspended", actor, reason.strip())
            return self._decode_record(conn.execute(
                "SELECT * FROM source_registry WHERE domain=?", (domain,)
            ).fetchone())

    def update_approved_settings(
        self,
        domain_or_url: str,
        *,
        category: str,
        actor: str,
        reason: str,
        topic_weights: Optional[Mapping[str, float]] = None,
    ) -> Dict[str, Any]:
        domain = normalize_domain(domain_or_url)
        self._require_actor_reason(actor, reason)
        if category not in VALID_CATEGORIES:
            raise ValueError(f"不支援的來源分類：{category}")
        clean_weights = self._validate_topic_weights(topic_weights or {})
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT status FROM source_registry WHERE domain=?", (domain,)
            ).fetchone()
            if row is None or row["status"] != "approved":
                raise ValueError("只有已核准來源可以修改設定")
            conn.execute(
                """UPDATE source_registry SET category=?,topic_weights_json=?,
                   reviewed_by=?,review_reason=?,updated_at=? WHERE domain=?""",
                (
                    category, json.dumps(clean_weights, ensure_ascii=False),
                    actor.strip(), reason.strip(), _now(), domain,
                ),
            )
            self._audit_sql(
                conn, domain, "settings_updated", actor,
                f"管理者更新來源設定；分類={category}；理由={reason.strip()}",
            )
            return self._decode_record(conn.execute(
                "SELECT * FROM source_registry WHERE domain=?", (domain,)
            ).fetchone())

    def is_approved(self, url_or_domain: str) -> bool:
        record = self.get(url_or_domain)
        return bool(record and record.get("status") == "approved")

    def get_audit_log(self, domain_or_url: Optional[str] = None) -> list[Dict[str, Any]]:
        with self._connect() as conn:
            if domain_or_url is None:
                rows = conn.execute(
                    "SELECT domain,action,actor,reason,timestamp FROM source_registry_audit ORDER BY id"
                ).fetchall()
            else:
                domain = normalize_domain(domain_or_url)
                rows = conn.execute(
                    """SELECT domain,action,actor,reason,timestamp
                       FROM source_registry_audit WHERE domain=? ORDER BY id""",
                    (domain,),
                ).fetchall()
            return [dict(row) for row in rows]
