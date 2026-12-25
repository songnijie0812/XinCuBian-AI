"""Offline diagnostics tests; no actual API calls."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_check import environment, inspect_job, main, show_review, produce, weekly
from agent_job import new_job
from agent_production import file_digest, write_json
from test_agent_job import fake_run, fake_prepare


class CheckTests(unittest.TestCase):
    def test_environment_does_not_print_key(self):
        out=[]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"OPENAI_API_KEY":"fictional-secret-value"}):
            environment(Path(tmp),out.append)
        self.assertNotIn("fictional-secret-value","\n".join(out))
        self.assertIn("API 金鑰設定: 有（尚未測試連線）",out)

    def test_saved_blocked_diagnostic_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            job=new_job(base,"test goal")
            run=fake_run(base)
            pkg,_=fake_prepare(base,run.stem,True)
            job.update(stage="blocked",run_id=run.stem,run_sha256=file_digest(run),package_id=pkg.stem,repair_attempts=2)
            path=base/"data"/"agent_jobs"/(job["job_id"]+".json")
            write_json(path,job)
            before=path.read_bytes()
            out=[]
            self.assertEqual(inspect_job(base,emit=out.append)["job_id"],job["job_id"])
            self.assertIn("最終分鏡主張","\n".join(out))
            self.assertIn("fixture missing evidence ID","\n".join(out))
            self.assertIn("已達修正上限","\n".join(out))
            self.assertEqual(path.read_bytes(),before)

    def test_explicit_resume_delegates(self):
        with patch("agent_check.subprocess.call",return_value=2) as call:
            self.assertEqual(main(["resume","a"*12,"--live"]),2)
            self.assertEqual(call.call_args.args[0][-3:],["resume","a"*12,"--live"])


    def test_produce_selects_latest_or_new(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            with patch("agent_check.subprocess.call",return_value=0) as call:
                self.assertEqual(produce(base),0)
                self.assertEqual(call.call_args.args[0][-4:],["resume",job["job_id"],"--live","--draft"])
                self.assertEqual(produce(base,new=True),0)
                self.assertEqual(call.call_args.args[0][-3:],["start","--live","--draft"])

    def test_review_is_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            run=fake_run(base)
            pkg,_=fake_prepare(base,run.stem)
            job.update(stage="awaiting_review",run_id=run.stem,run_sha256=file_digest(run),package_id=pkg.stem)
            path=base/"data"/"agent_jobs"/(job["job_id"]+".json")
            write_json(path,job)
            before=path.read_bytes();out=[]
            show_review(base,emit=out.append)
            self.assertIn("第 1 幕", "\n".join(out))
            self.assertIn("越南語：", "\n".join(out))
            self.assertEqual(path.read_bytes(),before)


    def test_weekly_reuses_same_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            with patch("agent_check.produce",return_value=0) as run:
                self.assertEqual(weekly(base),0)
                first=run.call_args.kwargs["job_id"]
                self.assertEqual(weekly(base),0)
                self.assertEqual(run.call_args.kwargs["job_id"],first)
                self.assertEqual(len(list((base/"data"/"agent_jobs").glob("*.json"))),1)
