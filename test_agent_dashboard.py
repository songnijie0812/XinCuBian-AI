import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from agent_dashboard_data import (
    demo_run, evidence_rows, get_package, get_run, get_week_plan, inspect_output, inspect_draft,
    inventory, memory_summary, save_feedback, save_week_plan, week_key,
)
from agent_production import file_digest, write_json
from test_agent_production import fixture


def create_work(base):
    package=fixture(with_card=True)
    package_id=package["sha256"]
    packages=base/"data"/"agent_storyboards"
    packages.mkdir(parents=True)
    write_json(packages/(package_id+".json"),package)
    folder=base/"outputs"/"agent_reviewed"/package_id[:16]
    folder.mkdir(parents=True)
    # Integrity-only fixture, not an actual movie or a usable public artifact.
    (folder/"video.mp4").write_bytes(b"fixture video")
    write_json(folder/"approval.json",{"sha256":package_id,"human_confirmed":True})
    write_json(folder/"quality_report.json",{"codes":["slow_intro"],"warnings":["fixture"]})
    write_json(folder/"render_receipt.json",{"storyboard_sha256":package_id,
               "video":"video.mp4","sha256":file_digest(folder/"video.mp4"),
               "quality_sha256":file_digest(folder/"quality_report.json"),
               "status":"awaiting_final_video_review","seconds":30})
    return folder,package


class DashboardTests(unittest.TestCase):
    def test_empty_inventory_and_demo(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            self.assertEqual(inventory(base)["runs"],[])
            path=demo_run(base)
            result=inventory(base)
            self.assertEqual(len(result["runs"]),1)
            self.assertTrue(result["runs"][0]["demo"])
            self.assertEqual(result["runs"][0]["api_calls"],0)
            row=get_run(base,path.stem)
            self.assertNotEqual(row["status"],"awaiting_human_review")
            self.assertFalse(row["human_approved"])

    def test_corrupt_and_unsafe_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            folder=base/"data"/"agent_runs"
            folder.mkdir(parents=True)
            (folder/"a12345678901.json").write_text("bad json")
            self.assertEqual(len(inventory(base)["errors"]),1)
            with self.assertRaises(ValueError):
                get_run(base,"../../.env")

    def test_work_inventory_and_feedback(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            folder,package=create_work(base)
            self.assertEqual(len(inventory(base)["outputs"]),1)
            report=inspect_output(base,folder.name)
            self.assertEqual(report["package"]["sha256"],package["sha256"])
            with self.assertRaises(ValueError):
                save_feedback(base,folder.name,["voice_mismatch"])
            save_feedback(base,folder.name,["voice_mismatch"],confirmed=True)
            self.assertEqual(len(memory_summary(base)),2)
            (folder/"video.mp4").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                inspect_output(base,folder.name)
            with self.assertRaises(ValueError):
                save_feedback(base,folder.name,["voice_mismatch"],confirmed=True)

    def test_draft_separate_inventory_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            folder,package=create_work(base)
            pid=package["sha256"]
            draft=base/"outputs"/"agent_drafts"/pid
            draft.parent.mkdir(parents=True)
            folder.rename(draft)
            (draft/"approval.json").unlink()
            write_json(draft/"draft.json",{"sha256":pid,"human_confirmed":False})
            receipt=json.loads((draft/"render_receipt.json").read_text())
            receipt.update(status="draft_video_ready",human_confirmed=False,ready_for_upload=False)
            write_json(draft/"render_receipt.json",receipt)
            inv=inventory(base)
            self.assertEqual(len(inv["drafts"]),1)
            self.assertEqual(inv["outputs"],[])
            self.assertFalse(inspect_draft(base,pid)["receipt"]["human_confirmed"])
            with self.assertRaises(ValueError):
                inspect_output(base,pid[:16])
            (draft/"video.mp4").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                inspect_draft(base,pid)

    def test_package_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            folder,package=create_work(base)
            package["content"]["plan"]["scenes"][0]["dialogue"]="modified"
            write_json(base/"data"/"agent_storyboards"/(package["sha256"]+".json"),package)
            self.assertEqual(inventory(base)["packages"],[])
            with self.assertRaises(ValueError):
                inspect_output(base,folder.name)

    def test_incomplete_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            folder=base/"outputs"/"agent_reviewed"/("a"*16)
            folder.mkdir(parents=True)
            self.assertEqual(inventory(base)["outputs"][0]["status"],"incomplete")
            with self.assertRaises(ValueError):
                inspect_output(base,folder.name)

    def test_evidence_from_index_not_model(self):
        content=fixture()["content"]
        content["report"]["claims"][0]["citations"]=[{"excerpt":"invented"}]
        _,refs=next(evidence_rows(content))
        self.assertNotIn("invented",refs[0]["excerpt"])

    def test_week_plan_local_and_scoped(self):
        now=datetime(2026,12,25,12,tzinfo=ZoneInfo("Asia/Taipei"))
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            self.assertEqual(get_week_plan(base,now)["topic"],"")
            save_week_plan(base,"垃圾清運資訊",now)
            self.assertEqual(get_week_plan(base,now)["topic"],"垃圾清運資訊")
            self.assertEqual(week_key(now),"2026-W52")
            with self.assertRaises(ValueError):
                save_week_plan(base,"",now)
            self.assertEqual(inventory(base)["runs"],[])

if __name__=="__main__":
    unittest.main()
