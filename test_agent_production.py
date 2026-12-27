"""Offline tests using mock image/TTS calls and real FFmpeg where installed."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from agent_production import digest, render, safe_plan, validate_package, validate_run, prepare, target_duration
from agent_sources_card import select_source
from evidence_engine import build_index
from agent_brand import register_reference, approve_voices, profile_sha, sha
from agent_policy import BASE, load_policy
from io import BytesIO


def synthetic_reference():
    from PIL import Image
    out=BytesIO()
    Image.new("RGB",(300,450),(125,180,160)).save(out,format="PNG")
    return out.getvalue()

def approved_art():
    return (BASE/load_policy()["brand"]["reference_path"]).read_bytes()


def fixture(with_card=False):
    # Synthetic fixture never to be used in a public informational video.
    sources=[{"url":"https://fixture.gov.tw/test"}]
    evidence=[{"url":sources[0]["url"],"text":"fixture synthetic evidence "*20}]
    eid=next(iter(build_index(evidence,sources)))
    report={"complete":True,"conflict":False,
            "claims":[{"claim":"synthetic fixture","scope":"fixture","location":"scene 1","status":"supported","evidence_ids":[eid]}],
            "reviews":{k:{"status":"pass","notes":"fixture"} for k in ("language","risk","creative")}}
    brand=load_policy()["brand"]
    binding={"profile":brand,"profile_sha256":profile_sha(brand),"image_sha256":sha(approved_art()),"voices":{"Mai":"coral","Minh":"onyx"}}
    plan=safe_plan({"characters":brand["description"],"scenes":[{"visual":"測試畫面","speaker":("Mai" if i%2==0 else "Minh"),"dialogue":"Xin chào!","zh":"你好！"} for i in range(4)]})
    plan["voice_choices"]={"Mai":"coral","Minh":"onyx"}
    content={"brand":binding,"plan":plan,"sources":sources,"evidence":evidence,"report":report,
             "status":"awaiting_human_review","screen_passed":True,"demo":False}
    if with_card:
        content.update(format=2,narrative_seconds=25,source_card=select_source(report,sources,evidence))
        content["plan"]=safe_plan(plan,25)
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

    def test_card_bound_to_approval(self):
        package=fixture(with_card=True)
        self.assertEqual(validate_package(package,package["sha256"])["plan"]["scenes"][-1]["end"],25)
        package["content"]["source_card"]["url"]="https://other.gov.tw/"
        package["sha256"]=digest(package["content"])
        with self.assertRaises(ValueError):
            validate_package(package,package["sha256"])

    def test_repair_uses_original_evidence_and_rescreens(self):
        from types import SimpleNamespace
        from agent_core import ResponseBudget
        blocked=fixture(with_card=True)
        old=blocked["content"]
        draft="original fixture draft"
        run={**old,"run_id":"a"*12,"topic":"fixture","draft":draft,
             "draft_sha256":hashlib.sha256(draft.encode()).hexdigest()}
        old.update(status="blocked",screen_passed=False,run_id=run["run_id"],original_draft=draft)
        blocked["sha256"]=digest(old)
        calls=[]
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text=json.dumps(old["plan"],ensure_ascii=False))
        budget=ResponseBudget(SimpleNamespace(responses=SimpleNamespace(create=create)),2)
        review=fixture()["content"]["report"]
        with patch("agent_production.approved_reference",return_value=(old["brand"],b"")),patch("video_gate.diagnose_sources",return_value=(run["sources"],[])),patch("video_gate.screen_script",return_value=(review,True)) as screen:
            result=prepare(budget,"mock","fixture soul",run,None,previous=blocked)
            self.assertIn("official_evidence",calls[0]["input"])
            self.assertIn("original fixture draft",calls[0]["input"])
            self.assertEqual(result["content"]["status"],"awaiting_human_review")
            self.assertNotEqual(result["sha256"],blocked["sha256"])
            self.assertEqual(screen.call_args.args[3],run["sources"])
            self.assertEqual(screen.call_args.kwargs["evidence"],run["evidence"])
            self.assertEqual(old["status"],"blocked")
            validate_package(result,result["sha256"])

    def test_human_feedback_requires_new_review_and_is_not_evidence(self):
        from types import SimpleNamespace
        from agent_core import ResponseBudget
        blocked=fixture(with_card=True)
        old=blocked["content"]
        draft="original fixture draft"
        run={**old,"run_id":"a"*12,"topic":"fixture","draft":draft,
             "draft_sha256":hashlib.sha256(draft.encode()).hexdigest()}
        old.update(status="awaiting_human_review",screen_passed=True,run_id=run["run_id"],original_draft=draft)
        blocked["sha256"]=digest(old)
        calls=[]
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text=json.dumps(old["plan"],ensure_ascii=False))
        budget=ResponseBudget(SimpleNamespace(responses=SimpleNamespace(create=create)),2)
        review=fixture()["content"]["report"]
        with patch("agent_production.approved_reference",return_value=(old["brand"],b"")),patch("video_gate.diagnose_sources",return_value=(run["sources"],[])),patch("video_gate.screen_script",return_value=(review,True)) as screen:
            result=prepare(budget,"mock","fixture soul",run,None,previous=blocked,review_note="核對報到與掛號欄位")
            self.assertIn("official_evidence",calls[0]["input"])
            self.assertIn("original fixture draft",calls[0]["input"])
            self.assertEqual(result["content"]["status"],"awaiting_human_review")
            self.assertNotEqual(result["sha256"],blocked["sha256"])
            self.assertEqual(screen.call_args.args[3],run["sources"])
            self.assertEqual(screen.call_args.kwargs["evidence"],run["evidence"])
            self.assertEqual(old["status"],"awaiting_human_review")
            self.assertIn("核對報到與掛號欄位",calls[0]["input"])
            self.assertEqual(result["content"]["human_revision"]["previous_package_id"],blocked["sha256"])
            self.assertEqual(result["content"]["evidence"],run["evidence"])
            validate_package(result,result["sha256"])

    def test_initial_format_retry_rescreens_once(self):
        from types import SimpleNamespace
        from agent_core import ResponseBudget
        template=fixture(with_card=True)["content"]
        draft="original fixture draft"
        run={**template,"run_id":"a"*12,"topic":"fixture","draft":draft,
             "draft_sha256":hashlib.sha256(draft.encode()).hexdigest()}
        import copy
        invalid=copy.deepcopy(template["plan"]["scenes"])
        invalid[2]["zh"]="   "
        responses=iter([{"scenes":invalid},{"scenes":template["plan"]["scenes"]}])
        calls=[]
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text=json.dumps(next(responses),ensure_ascii=False))
        budget=ResponseBudget(SimpleNamespace(responses=SimpleNamespace(create=create)),3)
        with patch("agent_production.approved_reference",return_value=(template["brand"],b"")),patch("video_gate.diagnose_sources",return_value=(run["sources"],[])),patch("video_gate.screen_script",return_value=(template["report"],True)) as screen:
            result=prepare(budget,"mock","fixture soul",run,None)
            self.assertEqual(len(calls),2)
            self.assertIn("前一次分鏡格式未通過",calls[1]["instructions"])
            self.assertIn("第 3 幕欄位 zh 為空",calls[1]["instructions"])
            fmt=calls[0]["text"]["format"]
            self.assertEqual(fmt["type"],"json_schema")
            self.assertTrue(fmt["strict"])
            fields=fmt["schema"]["properties"]["scenes"]["items"]["properties"]
            self.assertEqual(fields["speaker"]["enum"],["Mai","Minh"])
            import re
            for key, limit in (("visual",1200),("dialogue",175),("zh",64)):
                self.assertEqual(fields[key]["minLength"],1)
                self.assertEqual(fields[key]["maxLength"],limit)
                self.assertIsNone(re.search(fields[key]["pattern"],"   "))
                self.assertIsNotNone(re.search(fields[key]["pattern"],"  內容"))
            array_schema=fmt["schema"]["properties"]["scenes"]
            self.assertEqual((array_schema["minItems"],array_schema["maxItems"]),(4,6))
            self.assertIn("合併相鄰情境",calls[0]["instructions"])
            self.assertIn("120 字元",calls[0]["instructions"])
            self.assertIn("針對不合規的幕重寫",calls[1]["instructions"])
            self.assertEqual(json.loads(calls[0]["input"])["screened_script"],draft)
            self.assertEqual(result["content"]["plan"]["characters"],template["brand"]["profile"]["description"])
            screen.assert_called_once()
            self.assertEqual(result["content"]["status"],"awaiting_human_review")
            validate_package(result,result["sha256"])

    def test_dialogue_rejects_mixed_speakers_and_duplicate_chinese(self):
        from agent_quality import dialogue_issues
        cases = [
            ("Mai: Xin chào! Minh: Vâng.", "你好！", "speaker_label"),
            ("Xin chào! 職員：你好", "你好！", "dialogue_language"),
            ("請看官方網站", "請看官方網站", "dialogue_language"),
            ("Xin chào!", "Xin chào!", "subtitle_language"),
            ("xin " * 29, "你好", "dialogue_too_long"),
            ("Xin chào!", "好" * 65, "dialogue_too_long"),
        ]
        for vi, zh, code in cases:
            with self.subTest(code=code):
                self.assertIn(code, {k for k,_ in dialogue_issues({"dialogue":vi,"zh":zh})})
        self.assertEqual(dialogue_issues({"dialogue":"Mai ơi, mình đi nhé!", "zh":"阿梅，我們走吧！"}),[])
        self.assertEqual(dialogue_issues({"dialogue":"Lúc 08:00 nhé!", "zh":"早上08:00喔！"}),[])

    def test_retries_mixed_speaker_before_screen(self):
        from types import SimpleNamespace
        from agent_core import ResponseBudget
        import copy
        template=fixture(with_card=True)["content"]
        draft="original fixture draft"
        run={**template,"run_id":"a"*12,"topic":"fixture","draft":draft,
             "draft_sha256":hashlib.sha256(draft.encode()).hexdigest()}
        invalid=copy.deepcopy(template["plan"]["scenes"])
        invalid[0]["dialogue"]="Mai: Xin chào! Minh: Vâng."
        responses=iter([{"scenes":invalid},{"scenes":template["plan"]["scenes"]}])
        calls=[]
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text=json.dumps(next(responses),ensure_ascii=False))
        budget=ResponseBudget(SimpleNamespace(responses=SimpleNamespace(create=create)),3)
        with patch("agent_production.approved_reference",return_value=(template["brand"],b"")),patch("video_gate.diagnose_sources",return_value=(run["sources"],[])),patch("video_gate.screen_script",return_value=(template["report"],True)) as screen:
            result=prepare(budget,"mock","fixture soul",run,None)
            self.assertIn("說話者標籤",calls[1]["instructions"])
            screen.assert_called_once()
            self.assertEqual(result["content"]["plan"]["scenes"][0]["dialogue"],"Xin chào!")

    def test_empty_field_remains_blocked_with_precise_diagnostic(self):
        from agent_job import error_location
        from agent_production import StoryboardFieldError
        plan=fixture()["content"]["plan"]
        plan["scenes"][1]["dialogue"]=" "
        with self.assertRaises(StoryboardFieldError):
            try:
                safe_plan(plan)
            except StoryboardFieldError as exc:
                self.assertIn("第 2 幕欄位 dialogue 為空",error_location(exc))
                raise

    def test_adaptive_duration_retains_legacy(self):
        self.assertEqual(target_duration({"claims":[{}]*3}),45)
        self.assertEqual(target_duration({"claims":[{}]*4}),60)
        plan=fixture()["content"]["plan"]
        for duration in (25,30,40,45,55,60):
            self.assertEqual(safe_plan(plan,duration)["scenes"][-1]["end"],duration)
        with self.assertRaises(ValueError):
            safe_plan(plan,180)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_hd_encoding(self):
        from PIL import Image
        from agent_cinema import compose
        from media_engine import font_path,vietnamese_font_path
        try:
            font_path();vietnamese_font_path()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as tmp, patch("media_engine.ffmpeg",lambda:shutil.which("ffmpeg")):
            folder=Path(tmp)
            Image.new("RGB",(300,450),(120,150,180)).save(folder/"scene_01.png")
            with wave.open(str(folder/"voice_01.wav"),"wb") as wav:
                wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(24000)
                wav.writeframes(b"\0\0"*12000)
            plan={"scenes":[{"id":1,"start":0,"end":1,"dialogue":"Xin chào","zh":"你好","motion":"still"}]}
            movie,_=compose(folder,plan,False,"高畫質",draft=True)
            probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height","-of","json",str(movie)]))
            self.assertEqual(probe["streams"][0],{"width":1080,"height":1920})

    def test_voice_choices(self):
        plan=fixture()["content"]["plan"]
        plan["voice_choices"]={"Mai":"unknown"}
        self.assertEqual(safe_plan(plan)["voice_choices"],{"Mai":"coral","Minh":"onyx"})

    @unittest.skipUnless(shutil.which("ffmpeg"), "system ffmpeg required for offline encoding")
    def test_real_encoder_mock_assets(self):
        from PIL import Image
        import media_engine
        try:
            media_engine.font_path()
            media_engine.vietnamese_font_path()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        package=fixture(with_card=True)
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
            base=Path(tmp)
            source=base/"candidate.png"; source.write_bytes(approved_art())
            brand_folder=base/"brand"; register_reference(source,brand_folder,confirmed=True)
            approve_voices({"Mai":"coral","Minh":"onyx"},brand_folder,listened=True)
            output_folder=base/"output"
            with self.assertRaises(ValueError):
                render(None,package,"wrong",output_folder,log=lambda _:None,brand_folder=brand_folder)
            self.assertEqual(calls,[])
            output,receipt=render(None,package,package["sha256"],output_folder,log=lambda _:None,brand_folder=brand_folder)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size,1000)
            self.assertAlmostEqual(receipt["seconds"],30,delta=0.5)
            self.assertEqual(receipt["source_card_seconds"],5)
            timeline=json.loads((output_folder/"actual_timeline.json").read_text())
            self.assertEqual(timeline[-1]["id"],"source_card")
            self.assertAlmostEqual(timeline[-1]["end"]-timeline[-1]["start"],5)
            self.assertNotIn("timing_overrun",json.loads((output_folder/"quality_report.json").read_text())["codes"])
            # Check an actual decoded frame from the final MP4, not just the intermediate PNG.
            frame=base/"final_frame.png"
            subprocess.check_call(["ffmpeg","-v","error","-y","-ss",str(receipt["seconds"]-2),"-i",str(output),"-frames:v","1",str(frame)])
            from PIL import ImageChops,ImageStat
            with Image.open(frame) as decoded, Image.open(output_folder/"source_card.png") as card:
                expected=card.resize(decoded.size,Image.Resampling.NEAREST).convert("RGB")
                diff=ImageStat.Stat(ImageChops.difference(decoded.convert("RGB"),expected)).mean
                self.assertLess(max(diff),12)
            if shutil.which("ffprobe"):
                probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(output)]))
                self.assertAlmostEqual(float(probe["format"]["duration"]),receipt["seconds"],delta=0.5)
                self.assertEqual({s["codec_type"] for s in probe["streams"]},{"video","audio"})
                for stream in probe["streams"]:
                    self.assertAlmostEqual(float(stream["duration"]),receipt["seconds"],delta=0.5)
            self.assertEqual(receipt["api_calls_this_run"],8)
            self.assertFalse(receipt["ready_for_upload"])
            self.assertFalse(receipt["published"])
            # Restart with same approval: reuse assets without new paid calls.
            _,again=render(None,package,package["sha256"],output_folder,max_calls=0,log=lambda _:None,brand_folder=brand_folder)
            self.assertEqual(again["api_calls_this_run"],0)
            before=list(calls)
            _,redone=render(None,package,package["sha256"],output_folder,max_calls=1,redo_voice=[2],log=lambda _:None,brand_folder=brand_folder)
            self.assertEqual(calls[len(before):],["voice"])
            self.assertEqual(redone["api_calls_this_run"],1)
            self.assertTrue((output_folder/"quality_report.json").is_file())
            self.assertTrue((output_folder/"source_card.png").is_file())
            self.assertEqual(Image.open(output_folder/"source_card.png").size,(720,1280))
            self.assertEqual(json.loads((output_folder/"source_card.json").read_text())["url"],"https://fixture.gov.tw/test")
            self.assertEqual((output_folder/"characters.png").read_bytes(),approved_art())
            draft_folder=base/"draft"
            draft_folder.mkdir()
            from agent_production import write_json
            write_json(draft_folder/"draft.json",{"sha256":package["sha256"],"human_confirmed":False})
            for n in range(1,5):
                for name in (f"scene_{n:02}.png",f"voice_{n:02}.wav"):
                    shutil.copy2(output_folder/name,draft_folder/name)
            _,draft_receipt=render(None,package,package["sha256"],draft_folder,max_calls=0,log=lambda _:None,brand_folder=brand_folder,draft=True)
            self.assertEqual(draft_receipt["status"],"draft_video_ready")
            self.assertFalse(draft_receipt["human_confirmed"])
            self.assertFalse(draft_receipt["ready_for_upload"])
            self.assertFalse((draft_folder/"approval.json").exists())
            self.assertNotEqual(draft_receipt["source_card_sha256"],receipt["source_card_sha256"])
            with self.assertRaises(ValueError):
                render(None,package,package["sha256"],draft_folder,max_calls=0,brand_folder=brand_folder)
            (brand_folder/"reference.png").write_bytes(b"modified")
            with self.assertRaises(ValueError):
                render(None,package,package["sha256"],output_folder,log=lambda _:None,brand_folder=brand_folder)


if __name__=="__main__":
    unittest.main()
