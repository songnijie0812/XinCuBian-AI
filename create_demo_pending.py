
from sqlite_source_registry import SQLiteSourceRegistry

registry = SQLiteSourceRegistry("data/new_neighbor.db")

record = registry.discover(
    "https://new-neighbor-demo.example/",
    title="新厝邊 AI 流程測試網站",
    ai_suggestion={
        "category": "unknown",
        "topics": ["society_culture"],
        "reason": "系統整合測試用，尚未進行真實網站審查。",
        "confidence": None
    },
    discovered_by="integration_test"
)

print("測試網站建立成功")
print("網域：", record["domain"])
print("狀態：", record["status"])
print("AI 建議：", record["ai_suggestion"])
