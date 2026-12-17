
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

BASE_DIR = Path(__file__).resolve().parent

# 讀取 API 金鑰
load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("找不到 API Key")

client = OpenAI(api_key=api_key)

# 載入 Agent Soul
soul = (BASE_DIR / "soul.md").read_text(
    encoding="utf-8"
)

# 測試 Agent 是否理解自己的身分
try:
    response = client.responses.create(
        model="gpt-4.1-mini",
        instructions=soul,
        input="請介紹你自己、服務對象、核心使命及行為原則。"
    )

    print("新厝邊 AI Agent 啟動成功！")
    print("-" * 50)
    print(response.output_text)

except Exception as e:
    print("Agent 啟動失敗：")
    print(e)
