import tempfile
from pathlib import Path

from sqlite_source_registry import SQLiteSourceRegistry


def test_lifecycle_and_audit():
    with tempfile.TemporaryDirectory() as tmp:
        db = str(Path(tmp) / "test.db")
        registry = SQLiteSourceRegistry(db)
        pending = registry.discover(
            "https://newsite.example/news",
            title="新網站",
            ai_suggestion={"category": "quality_media", "topics": ["society_culture"]},
        )
        assert pending["status"] == "pending"
        assert registry.discover("https://newsite.example/again")["domain"] == "newsite.example"
        approved = registry.approve(
            "newsite.example",
            category="quality_media",
            actor="admin",
            reason="已檢查編輯政策及來源透明度",
        )
        assert approved["status"] == "approved"
        assert registry.is_approved("newsite.example")
        suspended = registry.suspend(
            "newsite.example", actor="admin", reason="待重新檢視"
        )
        assert suspended["status"] == "suspended"
        assert not registry.is_approved("newsite.example")
        log = registry.get_audit_log()
        assert [x["action"] for x in log] == ["discovered", "approved", "suspended"]


def test_reject_and_validation():
    with tempfile.TemporaryDirectory() as tmp:
        registry = SQLiteSourceRegistry(str(Path(tmp) / "test.db"))
        registry.discover("https://badsite.example/")
        rejected = registry.reject(
            "badsite.example", actor="admin", reason="無法確認發布者身分"
        )
        assert rejected["status"] == "rejected"
        try:
            registry.approve(
                "badsite.example", category="quality_media",
                actor="admin", reason="嘗試重複核准",
            )
        except ValueError:
            pass
        else:
            raise AssertionError("rejected source must not be approvable")


if __name__ == "__main__":
    test_lifecycle_and_audit()
    print("[TEST 1] SQLite 新網站登錄、核准、暫停及審核紀錄：PASS")
    test_reject_and_validation()
    print("[TEST 2] SQLite 拒絕流程與狀態驗證：PASS")
    print("全部 SQLite registry 測試通過！")
