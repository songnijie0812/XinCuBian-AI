import unittest
from unittest.mock import patch
import wave
from agent_cinema import motion_filter, scene_direction, MOTIONS, caption_overlay
from agent_quality import inspect_plan
from agent_production import safe_plan
from test_agent_production import fixture
from pathlib import Path
import tempfile

class CinemaTests(unittest.TestCase):
    def test_all_motions_bounded(self):
        for motion in MOTIONS:
            f=motion_filter(motion,120,(480,854),15)
            self.assertIn("d=120",f)
            self.assertIn("s=480x854",f)
        with self.assertRaises(ValueError):
            motion_filter("unknown",120,(480,854),15)

    def test_direction_defaults_and_validation(self):
        scene=scene_direction({},0,4)
        self.assertEqual(scene["beat"],"hook")
        self.assertEqual(scene_direction({},3,4)["beat"],"takeaway")
        with self.assertRaises(ValueError):
            scene_direction({"motion":"arbitrary filter"},0,4)
        plan=fixture()["content"]["plan"]
        self.assertEqual(safe_plan(plan), plan)

    def test_quality_warnings_are_not_approval(self):
        plan=fixture()["content"]["plan"]
        result=inspect_plan(plan,[{"id":1,"start":0,"end":40,"audio_seconds":39}])
        self.assertTrue(result["human_review_required"])
        self.assertIn("40.0", " ".join(result["warnings"]))
        self.assertTrue(any("重複" in w for w in result["warnings"]))

    def test_caption_overlay_transparent_background(self):
        from PIL import Image
        from media_engine import font_path,vietnamese_font_path
        try:
            font_path();vietnamese_font_path()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"caption.png"
            caption_overlay({"dialogue":"Xin chào, Đài Loan!","zh":"你好，臺灣！"},p,False,(480,854))
            with Image.open(p) as im:
                self.assertEqual(im.mode,"RGBA")
                self.assertEqual(im.getpixel((240,300))[3],0)
                self.assertGreater(im.getpixel((240,760))[3],0)

    def test_voice_preview_cache(self):
        import agent_voice_preview as preview
        calls=[]
        def mock_voice(client,text,voice,path):
            calls.append(voice)
            with wave.open(str(path),"wb") as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(24000)
                f.writeframes(b"\x00\x00"*24000)
        with tempfile.TemporaryDirectory() as t, patch.object(preview,"voice",mock_voice), patch.object(preview,"duration",lambda p:1):
            paths=preview.make_previews(None,t,{"Mai":"coral","Minh":"onyx"})
            self.assertEqual([p.name for p in paths],["Mai_coral.wav","Minh_onyx.wav"])
            preview.make_previews(None,t,{"Mai":"coral","Minh":"onyx"})
            self.assertEqual(calls,["coral","onyx"])

if __name__=="__main__":unittest.main()
