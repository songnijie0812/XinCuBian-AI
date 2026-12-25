"""Operating preferences, not OAuth consent or an active scheduler."""
from datetime import datetime, timedelta
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent


def load_policy():
    policy = json.loads((BASE / "agent_policy.json").read_text(encoding="utf-8"))
    if policy.get("version") != 1 or policy.get("episode_interval_days") != 7:
        raise ValueError("目前營運頻率限每七日一部")
    if policy.get("timezone") != "Asia/Taipei":
        raise ValueError("時區設定無效")
    if policy.get("scheduler_enabled") is not False or policy.get("publication") != {
        "target_privacy": "private", "public_requires_human": True, "external_actions_enabled": False
    }:
        raise ValueError("目前版本不啟用排程或外部自動操作")
    if not isinstance(policy.get("youtube_channel_id"), str) or not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", policy["youtube_channel_id"]):
        raise ValueError("YouTube 頻道 ID 設定無效")
    brand = policy.get("brand", {})
    if any(not isinstance(brand.get(k), str) or not brand[k].strip()
           for k in ("id", "name_zh", "name_vi", "description", "voice")):
        raise ValueError("品牌設定不完整")
    if brand["voice"] not in {"coral", "onyx", "sage", "alloy"}:
        raise ValueError("品牌聲線設定無效")
    return policy


def weekly_due(last_success_at, now=None):
    """Rolling 7-day eligibility from last successful private upload; no side effects."""
    tz = ZoneInfo(load_policy()["timezone"])
    now = now if now is not None else datetime.now(tz)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("需要含時區的現在時間")
    if last_success_at is None:
        return True
    last = datetime.fromisoformat(last_success_at)
    if last.tzinfo is None or last.utcoffset() is None:
        raise ValueError("上次成功時間須含時區")
    if last > now:
        raise ValueError("上次成功時間不可在未來")
    return now.astimezone(tz) >= last.astimezone(tz) + timedelta(days=7)


def brand_prompt():
    b = load_policy()["brand"]
    return ("本系列使用固定品牌角色：" + b["description"] +
            "。正式草稿至少安排一幕由「" + b["name_zh"] +
            "」說話，固定使用這個說話者名稱；其他配角隨故事調整。"
            "品牌角色不代表任何政府或真實人士，勿使用族群刻板印象。")


if __name__ == "__main__":
    print(json.dumps(load_policy(), ensure_ascii=False, indent=2))
