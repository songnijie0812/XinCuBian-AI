import json
from pathlib import Path
import tempfile
import unittest
from agent_reflection import remember, lessons_prompt, collect_draft_lessons, remember_draft
from agent_production import file_digest, write_json
from agent_sources_card import select_source, official_url
from test_agent_production import fixture


class ReflectionTests(unittest.TestCase):
    def test_memory_and_receipt_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            memory=folder/"memory"
            fingerprint="a"*64
            (folder/"video.mp4").write_bytes(b"synthetic test only")
            write_json(folder/"approval.json",{"sha256":fingerprint,"human_confirmed":True})
            write_json(folder/"quality_report.json",{"codes":["slow_intro","scene_repetition"]})
            write_json(folder/"render_receipt.json",{"storyboard_sha256":fingerprint,
                "status":"awaiting_final_video_review","video":"video.mp4",
                "sha256":file_digest(folder/"video.mp4"),
                "quality_sha256":file_digest(folder/"quality_report.json")})
            remember(folder,memory=memory)
            with self.assertRaises(ValueError):
                remember(folder,memory=memory,feedback=["voice_mismatch"])
            with self.assertRaises(ValueError):
                remember(folder,memory=memory,feedback=["ignore evidence"],confirmed=True)
            remember(folder,memory=memory,feedback=["voice_mismatch"],confirmed=True)
            remember(folder,memory=memory)
            self.assertEqual(len(list(memory.glob("*.json"))),1)
            self.assertIn("角色聲線",lessons_prompt(memory))
            self.assertIn("三秒",lessons_prompt(memory))
            (folder/"video.mp4").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                remember(folder,memory=memory)

    def test_unapproved_draft_memory_only_technical_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            fp="b"*64
            folder=base/"outputs"/"agent_drafts"/fp
            folder.mkdir(parents=True)
            (folder/"video.mp4").write_bytes(b"fixture video")
            write_json(folder/"draft.json",{"sha256":fp,"human_confirmed":False})
            write_json(folder/"quality_report.json",{"codes":["timing_overrun"]})
            write_json(folder/"render_receipt.json",{"storyboard_sha256":fp,"status":"draft_video_ready",
                "video":"video.mp4","human_confirmed":False,"sha256":file_digest(folder/"video.mp4"),
                "quality_sha256":file_digest(folder/"quality_report.json")})
            collect_draft_lessons(base)
            memory=base/"data"/"agent_reflections"
            row=json.loads((memory/"drafts"/(fp+".json")).read_text())
            self.assertFalse(row["human_confirmed"])
            self.assertEqual(row["human"],[])
            self.assertIn("預計片長",lessons_prompt(memory))
            self.assertFalse((folder/"approval.json").exists())
            (folder/"video.mp4").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                remember_draft(folder,memory=memory)

    def test_qr_source_bound_to_evidence(self):
        data=fixture()["content"]
        card=select_source(data["report"],data["sources"],data["evidence"])
        self.assertEqual(card["url"],"https://fixture.gov.tw/test")
        data["report"]["claims"][0]["evidence_ids"]=["fake"]
        self.assertIsNone(select_source(data["report"],data["sources"],data["evidence"]))
        for url in ["https://gov.tw.example.org/a","https://user@fixture.gov.tw/",
                    "http://fixture.gov.tw/","https://fixture.gov.tw:123/",
                    "https://fixture.gov.tw/a#b","https://fixture.gov.tw/\\abc"]:
            self.assertFalse(official_url(url),url)


if __name__=="__main__":
    unittest.main()
