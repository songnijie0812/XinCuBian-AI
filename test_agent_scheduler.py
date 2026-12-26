import tempfile
import unittest
from datetime import datetime, date, timedelta
from pathlib import Path
from unittest.mock import patch
from agent_scheduler import tick, TZ, status
from agent_job import new_job
from agent_production import write_json

DAY=datetime(2026,12,26,9,tzinfo=TZ)

class SchedulerTests(unittest.TestCase):
    def test_preview_and_early_date_no_calls(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.produce") as run:
            base=Path(tmp)
            tick(base, DAY, live=False)
            tick(base, DAY-timedelta(minutes=1), live=True)
            tick(base, DAY, live=True, not_before=date(2027,1,4))
            run.assert_not_called()
            self.assertFalse((base/"data").exists())

    def test_status_is_read_only_and_distinguishes_trigger(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.produce") as run:
            base=Path(tmp)
            messages=[]
            status(base,DAY,emit=messages.append)
            self.assertIn("沒有此主機的排程觸發紀錄"," ".join(messages))
            self.assertFalse((base/"data").exists())
            job=new_job(base)
            folder=base/"data"/"agent_schedule"
            folder.mkdir()
            write_json(folder/"day-2026-12-26.json",{"day":"2026-12-26","attempts":1,"job_id":job["job_id"]})
            messages=[]
            status(base,DAY,emit=messages.append)
            self.assertIn("觸發次數：1"," ".join(messages))
            self.assertIn("尚未確認產出待審影片"," ".join(messages))
            run.assert_not_called()

    def test_success_does_not_repeat(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.produce",return_value=0) as run:
            base=Path(tmp)
            tick(base,DAY,live=True)
            tick(base,DAY+timedelta(hours=1),live=True)
            run.assert_called_once()
            first=run.call_args.kwargs["job_id"]
            tick(base,DAY+timedelta(days=1),live=True)
            self.assertEqual(run.call_count,2)
            self.assertNotEqual(first,run.call_args.kwargs["job_id"])

    def test_failures_are_bounded_across_invocations(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.produce",return_value=2) as run:
            for h in range(5):
                tick(Path(tmp),DAY+timedelta(hours=h),live=True)
            self.assertEqual(run.call_count,2)
            self.assertEqual(run.call_args_list[0].kwargs["job_id"],run.call_args_list[1].kwargs["job_id"])

    def test_terminal_job_is_not_retried(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.produce",return_value=0) as run:
            base=Path(tmp)
            job=new_job(base)
            job["stage"]="draft_ready"
            write_json(base/"data"/"agent_jobs"/(job["job_id"]+".json"), job)
            folder=base/"data"/"agent_schedule"
            folder.mkdir()
            write_json(folder/"day-2026-12-26.json",{"day":"2026-12-26","attempts":1,"job_id":job["job_id"]})
            tick(base,DAY,live=True)
            run.assert_not_called()

if __name__=="__main__":
    unittest.main()
