from sqlite_source_registry import SQLiteSourceRegistry
from pathlib import Path

db = Path("data/new_neighbor.db")

print("資料庫存在：", db.exists())
print("資料庫位置：", db.resolve())

registry = SQLiteSourceRegistry(str(db))

records = registry.list_records()

print("\n===== 網站登錄紀錄 =====")

for item in records:
    print(
        item["domain"],
        "|",
        item["status"],
        "|",
        item.get("category")
    )

print("\n網站總數：", len(records))