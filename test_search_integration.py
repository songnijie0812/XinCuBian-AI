import tempfile
from pathlib import Path

from 期末.search_integration import integrate_sources
from source_registry import SourceRegistry


def test_multitopic_and_dynamic_priority():
    classification = {
        "success": True,
        "primary_topic": "health",
        "needs_review": False,
        "topics": [
            {"topic_id": "health", "topic_name": "就醫與健康", "role": "primary"},
            {"topic_id": "society_culture", "topic_name": "社會文化", "role": "secondary"},
        ],
    }
    with tempfile.TemporaryDirectory() as tmp:
        registry = SourceRegistry(str(Path(tmp) / "registry.json"))
        result = integrate_sources(
            [
                {"title": "健保署", "url": "https://www.nhi.gov.tw/ch"},
                {"title": "報導者", "url": "https://www.twreporter.org/a/test"},
                {"title": "未知站", "url": "https://example.org/story"},
            ],
            query="越南籍新住民健保及社會處境",
            classification=classification,
            registry=registry,
        )
        sources = result["sources"]
        assert len(sources) == 3
        nhi = next(x for x in sources if "nhi.gov.tw" in x["url"])
        rep = next(x for x in sources if "twreporter.org" in x["url"])
        unknown = next(x for x in sources if "example.org" in x["url"])
        assert nhi["topic_weights"]["health"] == 100
        assert rep["topic_weights"]["society_culture"] == 100
        assert unknown["registry_status"] == "pending"
        assert unknown["registry_approved"] is False
        assert unknown["quality_evaluation"]["overall_score"] is None
        assert unknown["quality_evaluation"]["score_status"] == "incomplete"
        assert result["summary"]["pending_review"] == 1


def test_dedup_and_invalid():
    classification = {
        "primary_topic": "health",
        "topics": [{"topic_id": "health", "topic_name": "健康", "role": "primary"}],
        "needs_review": False,
    }
    with tempfile.TemporaryDirectory() as tmp:
        result = integrate_sources(
            [
                {"title": "NHI", "url": "https://www.nhi.gov.tw/a?utm_source=x"},
                {"title": "NHI duplicate", "url": "https://www.nhi.gov.tw/a"},
                {"title": "Invalid", "url": "javascript:alert(1)"},
            ],
            query="健保",
            classification=classification,
            registry=SourceRegistry(str(Path(tmp) / "registry.json")),
        )
        assert len(result["sources"]) == 1
        assert result["summary"]["duplicate_count"] == 1


def test_registry_approval_overrides_unknown():
    classification = {
        "primary_topic": "society_culture",
        "topics": [{"topic_id": "society_culture", "topic_name": "社會文化", "role": "primary"}],
        "needs_review": False,
    }
    with tempfile.TemporaryDirectory() as tmp:
        registry = SourceRegistry(str(Path(tmp) / "registry.json"))
        registry.discover(
            "https://newspaper.example/",
            title="Example News",
            ai_suggestion={"category": "unknown", "topics": ["society_culture"]},
        )
        registry.approve(
            "newspaper.example",
            category="quality_media",
            actor="admin",
            reason="經管理者檢查編輯政策與資料來源後核准",
        )
        result = integrate_sources(
            [{"title": "Example News", "url": "https://newspaper.example/story"}],
            query="社會文化議題",
            classification=classification,
            registry=registry,
        )
        source = result["sources"][0]
        assert source["category"] == "quality_media"
        assert source["registry_status"] == "approved"
        assert source["registry_approved"] is True


if __name__ == "__main__":
    test_multitopic_and_dynamic_priority()
    print("[TEST 1] 多議題來源權重分開保留：PASS")
    test_dedup_and_invalid()
    print("[TEST 2] URL 去重與無效來源排除：PASS")
    test_registry_approval_overrides_unknown()
    print("[TEST 3] 管理者核准分類正式生效：PASS")
    print("全部 STEP 11 整合管線測試通過！")
