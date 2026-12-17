
import tempfile
from pathlib import Path

from sqlite_source_registry import SQLiteSourceRegistry
from search_integration import integrate_sources

# 建立獨立測試資料庫，不碰正式資料
with tempfile.TemporaryDirectory() as tmp:
    db_path = str(Path(tmp) / "test_new_neighbor.db")
    registry = SQLiteSourceRegistry(db_path)

    classification = {
        "success": True,
        "primary_topic": "society_culture",
        "needs_review": False,
        "topics": [
            {
                "topic_id": "society_culture",
                "topic_name": "社會文化",
                "role": "primary"
            }
        ]
    }

    # 模擬搜尋引擎找到一個新網站
    fake_sources = [
        {
            "title": "新厝邊測試網站",
            "url": "https://new-neighbor-test.example/article",
            "source_type": "web_search_source"
        }
    ]

    # 執行搜尋來源整合
    result = integrate_sources(
        fake_sources,
        query="新住民社會文化",
        classification=classification,
        registry=registry
    )

    print("\n[TEST 1] 搜尋結果是否出現新網站")
    print("來源數量：", len(result["sources"]))

    # 從 SQLite 讀取網站
    record = registry.get("new-neighbor-test.example")

    print("\n[TEST 2] 是否自動進入待審核")
    print("網站：", record["domain"])
    print("狀態：", record["status"])

    print("\n[TEST 3] AI 初步分類建議")
    print(record["ai_suggestion"])

    assert record["status"] == "pending"
    assert record["ai_suggestion"]["category"] == "unknown"
    assert result["summary"]["pending_review"] == 1

    print("\n前三項測試 PASS")
