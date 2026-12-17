
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from tools.official_search import (
    search_official,
    format_search_result
)

# ==========================================
# 1. 初始化
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("找不到 OPENAI_API_KEY")

client = OpenAI(api_key=api_key)

# ==========================================
# 2. 開始測試
# ==========================================

print("=" * 55)
print("新厝邊 AI｜官方資料搜尋測試")
print("=" * 55)

query = input(
    "\n請輸入想查詢的主題：\n> "
).strip()

if not query:
    print("搜尋內容不可為空。")
    raise SystemExit(1)

print("\n正在搜尋官方資料，請稍候...\n")

# ==========================================
# 3. 呼叫搜尋工具
# ==========================================

try:

    result = search_official(
        client=client,
        query=query
    )

    print(format_search_result(result))

    print("\n" + "=" * 55)

    if result["success"]:
        print("搜尋工具執行成功！")
        print(
            f"取得官方來源數量：{len(result['sources'])}"
        )
    else:
        print("搜尋未成功，請檢查結果。")

    print("=" * 55)

except Exception as e:

    print("\n搜尋發生錯誤：")
    print(type(e).__name__)
    print(str(e))
