import tempfile
import unittest
from datetime import datetime, date, timedelta
from pathlib import Path
from unittest.mock import patch
from agent_scheduler import tick, TZ
from agent_job import new_job
from agent_production import write_json

MONDAY=datetime(2026,12,28,9,tzinfo=TZ)

class SchedulerTests(unittest.TestCase):
    def test_preview_and_early_date_no_calls(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.weekly") as run:
            base=Path(tmp)
            tick(base, MONDAY, live=False)
            tick(base, MONDAY-timedelta(minutes=1), live=True)
            tick(base, MONDAY, live=True, not_before=date(2027,1,4))
            run.assert_not_called()
            self.assertFalse((base/"data").exists())

    def test_success_does_not_repeat(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.weekly",return_value=0) as run:
            base=Path(tmp)
            tick(base,MONDAY,live=True)
            tick(base,MONDAY+timedelta(hours=1),live=True)
            run.assert_called_once()
            tick(base,MONDAY+timedelta(days=7),live=True)
            self.assertEqual(run.call_count,2)

    def test_failures_are_bounded_across_invocations(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.weekly",return_value=2) as run:
            for h in range(5):
                tick(Path(tmp),MONDAY+timedelta(hours=h),live=True)
            self.assertEqual(run.call_count,2)

    def test_terminal_job_is_not_retried(self):
        with tempfile.TemporaryDirectory() as tmp, patch("agent_scheduler.weekly",return_value=0) as run:
            base=Path(tmp)
            job=new_job(base)
            job["stage"]="draft_ready"
            write_json(base/"data"/"agent_jobs"/(job["job_id"]+".json"), job)
            folder=base/"data"/"agent_weekly_runs"
            folder.mkdir()
            write_json(folder/"2026-W53.json",{"job_id":job["job_id"]})
            tick(base,MONDAY,live=True)
            run.assert_not_called()

if __name__=="__main__":
    unittest.main()
