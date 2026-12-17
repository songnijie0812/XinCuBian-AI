import tempfile
from pathlib import Path

from sqlite_source_registry import SQLiteSourceRegistry
from search_integration import integrate_sources


def main():
    classification = {
        "primary_topic": "society_culture",
        "topics": [{"topic_id": "society_culture", "topic_name": "社會文化", "role": "primary"}],
        "needs_review": False,
    }
    with tempfile.TemporaryDirectory() as tmp:
        registry = SQLiteSourceRegistry(str(Path(tmp) / "shared.db"))
        result = integrate_sources(
            [{"title": "待審核網站", "url": "https://unlisted-source.example/article"}],
            query="新住民社會處境",
            classification=classification,
            registry=registry,
        )
        assert result["summary"]["pending_review"] == 1
        pending = registry.get("unlisted-source.example")
        assert pending and pending["status"] == "pending"
        registry.approve(
            "unlisted-source.example",
            category="quality_media",
            actor="admin",
            reason="已完成管理者審查",
        )
        result2 = integrate_sources(
            [{"title": "待審核網站", "url": "https://unlisted-source.example/article"}],
            query="新住民社會處境",
            classification=classification,
            registry=registry,
        )
        item = result2["sources"][0]
        assert item["category"] == "quality_media"
        assert item["registry_status"] == "approved"
        assert item["registry_approved"] is True
    print("[TEST 1] SQLite 待審核到核准後，搜尋分類即時更新：PASS")


if __name__ == "__main__":
    main()
