import json
import tempfile
from pathlib import Path

from source_registry import SourceRegistry, normalize_domain


def run_tests():
    registry = SourceRegistry()
    record = registry.discover(
        "https://www.example.org/news?id=123",
        title="測試網站",
        ai_suggestion={
            "category": "quality_media",
            "topics": ["society_culture"],
            "reason": "AI 初步判斷為公共媒體。",
            "confidence": 0.82,
        },
    )
    assert record["domain"] == "www.example.org"
    assert record["status"] == "pending"
    assert record["category"] is None
    assert not registry.is_approved("www.example.org")
    print("[TEST 1] 新網站登錄預設待審核：PASS")

    duplicate = registry.discover("https://www.example.org/another-page")
    assert duplicate["domain"] == record["domain"]
    assert len(registry.list_records()) == 1
    print("[TEST 2] 同網域去重：PASS")

    assert record["ai_suggestion"]["category"] == "quality_media"
    assert record["status"] == "pending"
    print("[TEST 3] AI 建議不會自動核准：PASS")

    approved = registry.approve(
        "www.example.org",
        category="quality_media",
        actor="admin",
        reason="已人工確認機構背景及編輯資訊。",
        topic_weights={"society_culture": 92},
    )
    assert approved["status"] == "approved"
    assert registry.is_approved("https://www.example.org/story")
    print("[TEST 4] 管理者核准與正式分類：PASS")

    updated = registry.update_approved_settings(
        "www.example.org",
        actor="admin",
        reason="重新檢視後調整議題適用性。",
        topic_weights={"society_culture": 95},
    )
    assert updated["topic_weights"]["society_culture"] == 95
    assert len(registry.get_audit_log("www.example.org")) == 3
    print("[TEST 5] 已核准設定變更需管理者理由並留紀錄：PASS")

    suspended = registry.suspend(
        "www.example.org",
        actor="admin",
        reason="網站內容暫時無法正常查閱。",
    )
    assert suspended["status"] == "suspended"
    assert not registry.is_approved("www.example.org")
    print("[TEST 6] 暫停來源後不再視為核准：PASS")

    pending = registry.discover("https://bad.example.net")
    rejected = registry.reject(
        pending["domain"],
        actor="admin",
        reason="無法確認網站發布機構及資料責任。",
    )
    assert rejected["status"] == "rejected"
    assert not registry.is_approved("bad.example.net")
    print("[TEST 7] 管理者拒絕來源：PASS")

    try:
        registry.discover("http://insecure.example.com")
    except ValueError:
        pass
    else:
        raise AssertionError("非 HTTPS 網址應被拒絕")
    print("[TEST 8] 網址安全格式驗證：PASS")

    try:
        registry.approve(
            "bad.example.net",
            category="unknown",
            actor="admin",
            reason="測試",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("不合法分類應被拒絕")
    print("[TEST 9] 分類值驗證：PASS")

    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "source_registry.json"
        saved_registry = SourceRegistry(str(path))
        saved_registry.discover("https://persist.example.org")
        saved_registry.approve(
            "persist.example.org",
            category="official",
            actor="admin",
            reason="測試持久化。",
        )
        loaded_registry = SourceRegistry(str(path))
        assert loaded_registry.is_approved("persist.example.org")
        assert len(loaded_registry.get_audit_log()) == 2
    print("[TEST 10] JSON 儲存與重新載入：PASS")

    assert normalize_domain("HTTPS://WWW.EXAMPLE.ORG/path") == "www.example.org"
    print("[TEST 11] 網域正規化：PASS")

    print("\n全部 STEP 10.6.5 離線測試通過！")


if __name__ == "__main__":
    run_tests()
