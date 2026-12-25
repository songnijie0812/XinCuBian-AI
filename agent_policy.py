"""Operating preferences, not OAuth consent or an active scheduler."""
from datetime import datetime, timedelta
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent


def load_policy():
    policy = json.loads((BASE / "agent_policy.json").read_text(encoding="utf-8"))
    if policy.get("version") != 1 or policy.get("episode_interval_days") != 1:
        raise ValueError("目前營運頻率設定為每日一部")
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
           for k in ("id", "description", "reference_path", "reference_sha256")):
        raise ValueError("品牌設定不完整")
    roles = brand.get("roles", [])
    if not isinstance(roles, list) or len(roles) != 2 or not all(isinstance(r, dict) for r in roles):
        raise ValueError("必須設定兩位成人固定主角")
    if {r.get("id") for r in roles} != {"mai", "minh"} or {r.get("name") for r in roles} != {"Mai", "Minh"}:
        raise ValueError("角色識別碼不正確")
    for role in roles:
        if type(role.get("age")) is not int or role["age"] < 18 or role.get("voice_candidate") not in {"coral", "onyx", "sage", "alloy"}:
            raise ValueError("成人角色或候選聲線設定無效")
    return policy


def production_due(last_success_at, now=None):
    """Rolling daily eligibility utility; calendar scheduling is in agent_scheduler."""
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
    return now.astimezone(tz) >= last.astimezone(tz) + timedelta(days=load_policy()["episode_interval_days"])


# Historical import name retained; uses the current production frequency.
weekly_due = production_due

def brand_prompt():
    b = load_policy()["brand"]
    return ("本系列使用固定品牌角色：" + b["description"] +
            "。至少安排一幕由 Mai 或 Minh 說話，speaker 必須使用英文角色名 Mai 或 Minh；"
            "其他配角隨情境調整。不要以性別或國籍推測聲線或性格。"
            "兩位主角均為虛構成年人，勿使用族群刻板印象。")



if __name__ == "__main__":
    print(json.dumps(load_policy(), ensure_ascii=False, indent=2))
