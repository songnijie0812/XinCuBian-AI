"""Daily local review-draft scheduler for an always-on Linux host. No publication."""
import argparse
from datetime import date, datetime, timedelta, timezone
import fcntl
from pathlib import Path

from agent_check import produce
from agent_dashboard_data import read_object
from agent_job import load_job, new_job
from agent_production import write_json

BASE = Path(__file__).resolve().parent
TZ = timezone(timedelta(hours=8))
MAX_ATTEMPTS = 2
TERMINAL = {"draft_ready", "finished", "blocked", "draft_blocked", "waiting_voice"}


def tick(base, now=None, *, live=False, not_before=None, emit=print):
    """One hourly tick; run at most twice per day, one checkpointed job only."""
    now = now or datetime.now(TZ)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("需要時區")
    local = now.astimezone(TZ)
    due = datetime.combine(local.date(), datetime.min.time(), TZ) + timedelta(hours=9)
    if local < due or (not_before and local.date() < not_before):
        emit("尚未到今日排程時間（台灣每日 09:00）")
        return 0
    day = local.date().isoformat()
    emit("每日任務：" + day)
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
        state_file = folder / ("day-" + day + ".json")
        state = read_object(state_file) if state_file.exists() else {"day":day, "attempts":0, "job_id":None}
        attempts = state["attempts"]
        if state.get("day") != day or type(attempts) is not int or not 0 <= attempts <= MAX_ATTEMPTS:
            raise ValueError("排程紀錄異常")
        if state.get("job_id"):
            job = load_job(base, state["job_id"])
            if job["stage"] in TERMINAL:
                emit("今日任務狀態："+job["stage"]+"；不重複啟動")
                return 0
        if state.get("last_result") == 0 or attempts >= MAX_ATTEMPTS:
            emit("已完成今日觸發或達重試上限；不再自動執行")
            return 0
        if not state.get("job_id"):
            job = new_job(base)
            state["job_id"] = job["job_id"]
        state["attempts"] += 1
        state["last_started"] = local.isoformat()
        write_json(state_file,state)
        code = produce(base,job_id=state["job_id"])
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
