"""Weekly local review-draft scheduler for an always-on Linux host. No publication."""
import argparse
from datetime import date, datetime, timedelta, timezone
import fcntl
from pathlib import Path

from agent_check import weekly
from agent_dashboard_data import week_key, read_object
from agent_job import load_job
from agent_production import write_json

BASE = Path(__file__).resolve().parent
TZ = timezone(timedelta(hours=8))
MAX_ATTEMPTS = 2
TERMINAL = {"draft_ready", "finished", "blocked", "draft_blocked", "waiting_voice"}


def tick(base, now=None, *, live=False, not_before=None, emit=print):
    """One hourly tick; run at most twice per week, one checkpointed job only."""
    now = now or datetime.now(TZ)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("需要時區")
    local = now.astimezone(TZ)
    monday = local.date() - timedelta(days=local.weekday())
    due = datetime.combine(monday, datetime.min.time(), TZ) + timedelta(hours=9)
    if local < due or (not_before and local.date() < not_before):
        emit("尚未到本週排程時間（台灣週一 09:00）")
        return 0
    week = week_key(local)
    emit("週任務：" + week)
    if not live:
        emit("只檢查排程；未呼叫 API。")
        return 0
    base = Path(base)
    folder = base / "data" / "agent_schedule"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "scheduler.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            emit("另一個排程執行中；不重複操作")
            return 0
        state_file = folder / (week + ".json")
        state = read_object(state_file) if state_file.exists() else {"week":week, "attempts":0}
        attempts = state["attempts"]
        if state.get("week") != week or type(attempts) is not int or not 0 <= attempts <= MAX_ATTEMPTS:
            raise ValueError("排程紀錄異常")
        weekly_file = base / "data" / "agent_weekly_runs" / (week + ".json")
        if weekly_file.exists():
            job = load_job(base, read_object(weekly_file)["job_id"])
            if job["stage"] in TERMINAL:
                emit("本週任務狀態："+job["stage"]+"；不重複啟動")
                return 0
        if state.get("last_result") == 0 or attempts >= MAX_ATTEMPTS:
            emit("已完成本週觸發或達重試上限；不再自動執行")
            return 0
        state["attempts"] += 1
        state["last_started"] = local.isoformat()
        write_json(state_file,state)
        code = weekly(base)
        state["last_result"] = code
        write_json(state_file,state)
        return code


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live",action="store_true",help="明確設定此台主機可呼叫 API 製作本機待審影片")
    p.add_argument("--not-before",type=date.fromisoformat,help="第一次執行日期 YYYY-MM-DD")
    a = p.parse_args()
    try:
        return tick(BASE,live=a.live,not_before=a.not_before)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print("排程停止："+type(exc).__name__)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
