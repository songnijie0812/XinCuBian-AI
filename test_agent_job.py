import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from agent_job import new_job,advance,load_job
from agent_production import write_json,digest,file_digest
from test_agent_production import fixture


def fake_run(base):
    content=fixture()["content"]
    run_id="a"*12
    draft="fixture draft"
    row={"run_id":run_id,"demo":False,"status":"awaiting_human_review","draft":draft,
         "draft_sha256":hashlib.sha256(draft.encode()).hexdigest(),"topic":"fixture",
         "sources":content["sources"],"evidence":content["evidence"],"report":content["report"]}
    folder=base/"data"/"agent_runs";folder.mkdir(parents=True,exist_ok=True)
    path=folder/(run_id+".json");write_json(path,row);return path


def fake_prepare(base,run_id,blocked=False):
    package=fixture(with_card=True)
    package["content"]["run_id"]=run_id
    if blocked:
        package["content"].update(status="blocked",screen_passed=False)
        package["content"]["report"]["validation_errors"]=["fixture missing evidence ID"]
    package["sha256"]=digest(package["content"])
    folder=base/"data"/"agent_storyboards";folder.mkdir(parents=True,exist_ok=True)
    path=folder/(package["sha256"]+".json");write_json(path,package);return path,2


class JobTests(unittest.TestCase):
    def test_skill_manifest_loaded(self):
        from agent_skill_manifest import load_skill_context
        self.assertIn("prepare_storyboard",load_skill_context())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"skill.json";p.write_text('{"version":1,"decision_skills":{}}')
            with self.assertRaises(ValueError):
                load_skill_context(p)

    def test_goal_voice_pause_resume_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            job=new_job(base,"為越南新住民製作生活資訊")
            path=fake_run(base)
            with patch("agent_job.run_live",return_value=path) as run,patch("agent_job.approved_reference",side_effect=ValueError("not approved")),patch("agent_job.prepare_live") as prep:
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"waiting_voice")
                run.assert_called_once()
                self.assertIn("越南新住民",run.call_args.kwargs["goal_prompt"])
                prep.assert_not_called()
            with patch("agent_job.run_live") as run,patch("agent_job.approved_reference"),patch("agent_job.prepare_live",side_effect=lambda base,client,registry,rid,**kw:fake_prepare(base,rid)) as prep,patch("agent_job.render_reviewed") as render:
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"awaiting_review")
                run.assert_not_called();prep.assert_called_once();render.assert_not_called()
                with self.assertRaises(PermissionError):
                    advance(base,job["job_id"],None,None,confirmed=True,live=True,approval="wrong",facts=True,language=True,risk=True,on_event=lambda _:None)
                render.assert_not_called()
            pid=result["package_id"]
            with patch("agent_job.run_live") as run,patch("agent_job.prepare_live") as prep,patch("agent_job.render_reviewed",return_value=("video.mp4",{"sha256":"fixture"})) as render,patch("agent_job.inspect_output"):
                result=advance(base,job["job_id"],None,None,confirmed=True,offline=True,approval=pid,facts=True,language=True,risk=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"finished")
                self.assertTrue(render.call_args.kwargs["offline"])
                run.assert_not_called();prep.assert_not_called()
                advance(base,job["job_id"],None,None,confirmed=True,offline=True,on_event=lambda _:None)
                render.assert_called_once()

    def test_autonomous_draft_without_human_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); job=new_job(base,"fixture")
            path=fake_run(base)
            with patch("agent_job.run_live",return_value=path),patch("agent_job.approved_reference"),patch("agent_job.prepare_live",side_effect=lambda base,client,registry,rid,**kw:fake_prepare(base,rid)),patch("agent_job.render_draft",return_value=("draft.mp4",{"sha256":"draft"})) as render,patch("agent_job.render_reviewed") as formal:
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,draft=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"draft_ready")
                self.assertEqual(result["draft_video_sha256"],"draft")
                render.assert_called_once()
                formal.assert_not_called()
                with self.assertRaises(PermissionError):
                    advance(base,job["job_id"],None,None,confirmed=True,live=True,draft=True,approval=result["package_id"],on_event=lambda _:None)

    def test_blocked_draft_no_prepare(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            path=fake_run(base)
            import json
            row=json.loads(path.read_text());row["status"]="step_limit";write_json(path,row)
            with patch("agent_job.run_live",return_value=path),patch("agent_job.prepare_live") as prep:
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"draft_blocked");prep.assert_not_called()

    def test_repair_saved_blocked_storyboard_and_stop_at_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            path=fake_run(base)
            blocked,_=fake_prepare(base,path.stem,True)
            # Simulate a job created by the previous version.
            job.update(stage="blocked",run_id=path.stem,run_sha256=file_digest(path),package_id=blocked.stem)
            write_json(base/"data"/"agent_jobs"/(job["job_id"]+".json"),job)
            with patch("agent_job.run_live") as run,patch("agent_job.prepare_live",side_effect=lambda base,client,registry,rid,**kw:fake_prepare(base,rid)) as repair,patch("agent_job.render_reviewed") as render:
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"awaiting_review")
                self.assertEqual(result["previous_packages"],[blocked.stem])
                self.assertEqual(result["repair_attempts"],1)
                self.assertEqual(repair.call_args.kwargs["previous_package_id"],blocked.stem)
                self.assertTrue(blocked.exists())
                run.assert_not_called();render.assert_not_called()
                with self.assertRaises(PermissionError):
                    advance(base,job["job_id"],None,None,confirmed=True,live=True,approval=blocked.stem,facts=True,language=True,risk=True,on_event=lambda _:None)
                render.assert_not_called()

    def test_human_revision_retains_job_and_invalidates_old_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            path=fake_run(base)
            old,_=fake_prepare(base,path.stem)
            job.update(stage="awaiting_review",run_id=path.stem,run_sha256=file_digest(path),package_id=old.stem)
            write_json(base/"data"/"agent_jobs"/(job["job_id"]+".json"),job)
            def revised(base,client,registry,rid,**kw):
                import json
                package=json.loads(old.read_text())
                package["content"]["human_revision"]={"note":kw["review_note"],"previous_package_id":old.stem}
                package["sha256"]=digest(package["content"])
                dest=old.with_name(package["sha256"]+".json")
                write_json(dest,package)
                return dest,2
            with patch("agent_job.run_live") as run,patch("agent_job.prepare_live",side_effect=revised) as prep,patch("agent_job.render_reviewed") as render:
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,review_note="核對時間欄位",on_event=lambda _:None)
                self.assertEqual(result["stage"],"awaiting_review")
                self.assertNotEqual(result["package_id"],old.stem)
                self.assertEqual(result["human_rejections"][0]["package_id"],old.stem)
                self.assertEqual(prep.call_args.kwargs["review_note"],"核對時間欄位")
                self.assertTrue(old.exists())
                run.assert_not_called()
                render.assert_not_called()
                with self.assertRaises(PermissionError):
                    advance(base,job["job_id"],None,None,confirmed=True,live=True,approval=old.stem,facts=True,language=True,risk=True,on_event=lambda _:None)
                render.assert_not_called()
            from agent_dashboard_actions import render_reviewed
            with self.assertRaises(PermissionError):
                render_reviewed(base,None,None,old.stem,operator=True,confirmed=True,facts_confirmed=True,language_confirmed=True,risk_confirmed=True,offline=True)

    def test_repair_budget_persists_and_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            path=fake_run(base)
            blocked,_=fake_prepare(base,path.stem,True)
            with patch("agent_job.run_live",return_value=path),patch("agent_job.approved_reference"),patch("agent_job.prepare_live",return_value=(blocked,2)) as repair,patch("agent_job.render_reviewed") as render:
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"blocked")
                self.assertEqual(result["repair_attempts"],2)
                self.assertEqual(repair.call_count,3)
                advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(repair.call_count,3)
                render.assert_not_called()

    def test_valueerror_checkpoint_does_not_leak_or_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            path=fake_run(base)
            with patch("agent_job.run_live",return_value=path),patch("agent_job.approved_reference"),patch("agent_job.prepare_live",side_effect=ValueError("private-example")):
                with self.assertRaises(ValueError):
                    advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
            result=load_job(base,job["job_id"])
            self.assertEqual(result["run_id"],path.stem)
            self.assertEqual(result["stage"],"preparing")
            self.assertIn("ValueError",result["events"][-1]["message"])
            self.assertNotIn("private-example",result["events"][-1]["message"])

    def test_interrupted_stage_retries_without_replanning(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);job=new_job(base,"fixture")
            path=fake_run(base)
            with patch("agent_job.run_live",return_value=path),patch("agent_job.approved_reference"),patch("agent_job.prepare_live",side_effect=RuntimeError("fixture")):
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"interrupted")
                self.assertEqual(result["run_id"],path.stem)
            with patch("agent_job.run_live") as run,patch("agent_job.approved_reference"),patch("agent_job.prepare_live",side_effect=lambda base,client,registry,rid,**kw:fake_prepare(base,rid)):
                result=advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)
                self.assertEqual(result["stage"],"awaiting_review");run.assert_not_called()
            path.write_text("{}")
            with self.assertRaises(ValueError):
                advance(base,job["job_id"],None,None,confirmed=True,live=True,on_event=lambda _:None)

if __name__=="__main__":
    unittest.main()
