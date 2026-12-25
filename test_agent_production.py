"""Offline tests using mock image/TTS calls and real FFmpeg where installed."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import wave

from agent_production import digest, render, safe_plan, validate_package, validate_run
from evidence_engine import build_index

def fixture():
    # Synthetic fixture never to be used in a public informational video.
    sources=[{"url":"https://fixture.gov.tw/test"}]
    evidence=[{"url":sources[0]["url"],"text":"fixture synthetic evidence "*20}]
    eid=next(iter(build_index(evidence,sources)))
    report={"complete":True,"conflict":False,
            "claims":[{"claim":"synthetic fixture","scope":"fixture","location":"scene 1","status":"supported","evidence_ids":[eid]}],
            "reviews":{k:{"status":"pass","notes":"fixture"} for k in ("language","risk","creative")}}
    plan=safe_plan({"characters":"虛構圓形角色","scenes":[{"visual":"測試畫面","speaker":"測試","dialogue":"Xin chào!","zh":"你好！"} for _ in range(4)]})
    content={"plan":plan,"sources":sources,"evidence":evidence,"report":report,
             "status":"awaiting_human_review","screen_passed":True,"demo":False}
    return {"content":content,"sha256":digest(content)}


class ProductionTests(unittest.TestCase):
    def test_tampered_plan(self):
        package=fixture()
        approval=package["sha256"]
        package["content"]["plan"]["scenes"][0]["dialogue"]="tampered"
        with self.assertRaises(ValueError):
            validate_package(package,approval)

    def test_blocked(self):
        package=fixture()
        package["content"]["screen_passed"]=False
        package["sha256"]=digest(package["content"])
        with self.assertRaises(ValueError):
            validate_package(package,package["sha256"])

    def test_invalid_evidence(self):
        package=fixture()
        package["content"]["report"]["claims"][0]["evidence_ids"]=["invalid"]
        package["sha256"]=digest(package["content"])
        with self.assertRaises(ValueError):
            validate_package(package,package["sha256"])

    def test_no_old_report(self):
        package=fixture()["content"]
        draft="test"
        run={**package,"draft":draft,"draft_sha256":hashlib.sha256(draft.encode()).hexdigest()}
        validate_run(run)
        run["draft"]="modified"
        with self.assertRaises(ValueError):
            validate_run(run)

    def test_voice_choices(self):
        plan=fixture()["content"]["plan"]
        plan["voice_choices"]={"測試":"unknown"}
        self.assertEqual(safe_plan(plan)["voice_choices"],{"測試":"coral"})

    @unittest.skipUnless(shutil.which("ffmpeg"), "system ffmpeg required for offline encoding")
    def test_real_encoder_mock_assets(self):
        from PIL import Image
        import media_engine
        try:
            media_engine.font_path()
            media_engine.vietnamese_font_path()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        package=fixture()
        calls=[]
        def image(client,prompt,path,reference=None):
            calls.append("image")
            Image.new("RGB",(300,450),(125,180,160)).save(path)
        def voice(client,text,speaker,path):
            calls.append("voice")
            with wave.open(str(path),"wb") as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(24000)
                f.writeframes(b"\x00\x00"*24000)
        with tempfile.TemporaryDirectory() as tmp, patch("visual_studio.make_image",image), patch("media_engine.voice",voice), patch("media_engine.ffmpeg",lambda:shutil.which("ffmpeg")):
            with self.assertRaises(ValueError):
                render(None,package,"wrong",tmp,log=lambda _:None)
            self.assertEqual(calls,[])
            output,receipt=render(None,package,package["sha256"],tmp,log=lambda _:None)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size,1000)
            self.assertGreaterEqual(receipt["seconds"],30)
            self.assertEqual(receipt["api_calls_this_run"],9)
            self.assertFalse(receipt["ready_for_upload"])
            self.assertFalse(receipt["published"])
            # Restart with same approval: reuse assets without new paid calls.
            _,again=render(None,package,package["sha256"],tmp,max_calls=0,log=lambda _:None)
            self.assertEqual(again["api_calls_this_run"],0)


if __name__=="__main__":
    unittest.main()
