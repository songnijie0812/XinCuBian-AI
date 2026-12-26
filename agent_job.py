"""Autonomous local production job, checkpointed across human gates. No website required."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import traceback
from uuid import uuid4

from agent_core import GOAL
from agent_policy import BASE
from agent_brand import DEFAULT_DIR, approved_reference
from agent_dashboard_actions import run_live, prepare_live, render_reviewed, render_draft, bounded
from agent_dashboard_data import get_run, get_package, inspect_output, read_object
from agent_production import validate_run, validate_package, write_json, file_digest, StoryboardFieldError

JOB_ID=re.compile(r"[a-f0-9]{12}")


def error_location(exc):
    # Report only known local code names and line numbers, not arbitrary exception text.
    allowed={"agent_job.py","agent_dashboard_actions.py","agent_production.py","visual_studio.py",
             "agent_brand.py","agent_cinema.py","agent_sources_card.py","agent_skill_manifest.py","video_gate.py"}
    frames=[f for f in traceback.extract_tb(exc.__traceback__) if Path(f.filename).name in allowed]
    if frames:
        f=frames[-1]
        label = f"{type(exc).__name__} / {Path(f.filename).name}:{f.lineno} ({f.name})"
        if isinstance(exc, StoryboardFieldError):
            label += "；" + str(exc)
        return label
    return type(exc).__name__


def now():
    return datetime.now(timezone.utc).isoformat()


def job_path(base, job_id):
    if not isinstance(job_id,str) or not JOB_ID.fullmatch(job_id):
        raise ValueError("無效任務 ID")
    return Path(base)/"data"/"agent_jobs"/(job_id+".json")


def load_job(base,job_id):
    row=read_object(job_path(base,job_id))
    if row.get("job_id")!=job_id or row.get("format")!=1:
        raise ValueError("任務紀錄版本不符")
    return row


def checkpoint(base,row,stage,message):
    row["stage"]=stage
    row["updated_at"]=now()
    row.setdefault("events",[]).append({"at":row["updated_at"],"stage":stage,"message":message})
    write_json(job_path(base,row["job_id"]),row)


def new_job(base,goal=GOAL):
    if not isinstance(goal,str) or not goal.strip() or len(goal)>600:
        raise ValueError("任務目標需要 1–600 字")
    job_id=uuid4().hex[:12]
    path=job_path(base,job_id);path.parent.mkdir(parents=True,exist_ok=True)
    row={"format":1,"job_id":job_id,"goal":goal.strip(),"run_id":None,"run_sha256":None,
         "package_id":None,"stage":"new","created_at":now(),"events":[]}
    checkpoint(base,row,"new","收到任務目標")
    return row


@contextmanager
def job_lock(base,job_id):
    p=job_path(base,job_id).with_suffix(".lock")
    try:
        with p.open("x",encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except FileExistsError as exc:
        raise ValueError("此任務正在操作；若程序曾中斷，請確認工作已停止再清除鎖檔") from exc
    try:
        yield
    finally:
        p.unlink(missing_ok=True)


def advance(base,job_id,client,registry,*,confirmed=False,live=False,offline=False,
            approval=None,facts=False,language=False,risk=False,limit=18,media_limit=13,review_note=None,draft=False,
            model="gpt-4.1-mini",mode="高畫質",brand_folder=DEFAULT_DIR,on_event=print):
    """Run only missing stages; final storyboard must be reviewed before rendering."""
    if confirmed is not True or (live is True)==(offline is True):
        raise PermissionError("須明確選擇本次正式操作或離線重編碼")
    if draft and approval:
        raise PermissionError("草稿與核准模式不可混用")
    if live:
        bounded(limit,18);bounded(media_limit,13)
    base=Path(base)
    with job_lock(base,job_id):
        job=load_job(base,job_id)
        def mark(stage,message):
            checkpoint(base,job,stage,message)
            on_event(stage+"："+message)
        try:
            if job["stage"]=="finished":
                inspect_output(base,job["package_id"][:16])
                return job
            if job["stage"]=="draft_blocked":
                return job
            if not job.get("run_id"):
                if offline:
                    raise ValueError("離線模式不能啟動選題與查證")
                mark("planning","LLM 自主選題、搜尋、撰稿與初篩")
                path=run_live(base,client,registry,operator=True,confirmed=True,limit=limit,model=model,
                              goal_prompt=job["goal"],on_event=lambda e:on_event(str(e.get("action"))+"："+str(e.get("outcome"))))
                job["run_id"]=path.stem
                job["run_sha256"]=file_digest(path)
                mark("draft_saved","已保存本次腳本及查證紀錄")
            rp=base/"data"/"agent_runs"/(job["run_id"]+".json")
            run=get_run(base,job["run_id"])
            if file_digest(rp)!=job.get("run_sha256"):
                raise ValueError("任務原始腳本紀錄已變更")
            try:
                validate_run(run)
            except (ValueError,TypeError,KeyError):
                mark("draft_blocked", "規劃或工具執行失敗；保留執行紀錄，不進入製作" if run.get("status")=="error" else "自主腳本未通過初篩；保留紀錄，不進入製作")
                return job
            if not job.get("package_id"):
                if offline:
                    raise ValueError("離線模式不能生成新的正式分鏡")
                try:
                    approved_reference(brand_folder)
                except ValueError:
                    mark("waiting_voice","需要實際試聽並確認品牌聲線，再繼續此任務")
                    return job
                mark("preparing","自主轉換分鏡並再次查證（含一次格式重試，最多 3 次 GPT 呼叫）")
                path,_=prepare_live(base,client,registry,job["run_id"],operator=True,confirmed=True,
                                    model=model,brand_folder=brand_folder)
                job["package_id"]=path.stem
                mark("storyboard_saved","已保存正式分鏡包")
            package=get_package(base,job["package_id"])
            if package["content"].get("run_id")!=job["run_id"]:
                raise ValueError("分鏡不屬於此任務")
            if review_note is not None:
                if approval or not live or job["stage"] not in ("awaiting_review","draft_ready") or not review_note.strip() or len(review_note)>1000:
                    raise ValueError("僅可退回待人工審核分鏡，須提供理由，不得同時核准")
                validate_package(package,job["package_id"])
                old_id=job["package_id"]
                job.setdefault("human_rejections",[]).append({"package_id":old_id,"note":review_note})
                mark("human_revising","人工退回，依官方原文修正並重新查證")
            pending = job.get("human_rejections",[])
            if pending and pending[-1]["package_id"]==job["package_id"]:
                if approval or not live:
                    raise PermissionError("此分鏡已退回，須先正式修正")
                old_id=job["package_id"]
                path,_=prepare_live(base,client,registry,job["run_id"],operator=True,confirmed=True,
                                     model=model,brand_folder=brand_folder,previous_package_id=old_id,review_note=pending[-1]["note"])
                if path.stem==old_id:
                    raise ValueError("退回後必須產生新的分鏡")
                job.setdefault("previous_packages",[]).append(old_id)
                job["package_id"]=path.stem
                mark("storyboard_saved","已保存人工退回後的新分鏡與查證報告")
                package=get_package(base,job["package_id"])
                if package["content"].get("run_id")!=job["run_id"]:
                    raise ValueError("修正分鏡不屬於此任務")
            while package["content"].get("status")=="blocked" and package["content"].get("screen_passed") is False:
                errors = package["content"].get("report", {}).get("validation_errors", [])
                for error in errors:
                    on_event("查證未通過："+str(error)[:240])
                if approval or not live or job.get("repair_attempts",0)>=2:
                    mark("blocked","最終分鏡初篩未通過；停止生成影音，保留歷史分鏡")
                    return job
                old_id=job["package_id"]
                job["repair_attempts"]=job.get("repair_attempts",0)+1
                mark("repairing",f"第 {job['repair_attempts']}/2 次分鏡修正及重新查證（最多 2 次 GPT 呼叫）")
                path,_=prepare_live(base,client,registry,job["run_id"],operator=True,confirmed=True,
                                    model=model,brand_folder=brand_folder,previous_package_id=old_id)
                job.setdefault("previous_packages",[]).append(old_id)
                job["package_id"]=path.stem
                mark("storyboard_saved","已保存修正分鏡與新的審核報告")
                package=get_package(base,job["package_id"])
                if package["content"].get("run_id")!=job["run_id"]:
                    raise ValueError("修正分鏡不屬於此任務")
            try:
                validate_package(package,job["package_id"])
            except (ValueError,TypeError,KeyError):
                mark("blocked","分鏡完整性或查證驗證未通過；停止生成影音")
                return job
            if draft:
                folder=base/"outputs"/"agent_drafts"/job["package_id"]
                receipt_path=folder/"render_receipt.json"
                if job["stage"]=="draft_ready" and receipt_path.is_file():
                    receipt=read_object(receipt_path)
                    if (receipt.get("status")=="draft_video_ready" and receipt.get("human_confirmed") is False
                        and receipt.get("storyboard_sha256")==job["package_id"] and receipt.get("sha256")==job.get("draft_video_sha256")
                        and file_digest(folder/"video.mp4")==receipt["sha256"] and file_digest(folder/"quality_report.json")==receipt.get("quality_sha256")):
                        on_event("草稿已存在："+str(folder/"video.mp4")); return job
                mark("draft_rendering","自主生成待審影音，不記為人工核准")
                output,receipt=render_draft(base,client,registry,job["package_id"],operator=True,confirmed=True,
                    limit=media_limit,offline=offline,mode=mode,brand_folder=brand_folder,on_event=on_event)
                job["draft_video_sha256"]=receipt["sha256"]
                mark("draft_ready","待審影片完成："+str(output))
                return job
            if not approval:
                mark("awaiting_review","等待人工核對事實、翻譯與風險；核對碼："+job["package_id"])
                return job
            if approval!=job["package_id"] or not all(x is True for x in (facts,language,risk)):
                raise PermissionError("必須核准這一份分鏡並完成三項人工確認")
            mark("rendering","根據已核對分鏡生成或重用素材並合成 MP4")
            output,receipt=render_reviewed(base,client,registry,approval,operator=True,confirmed=True,
                                           facts_confirmed=facts,language_confirmed=language,risk_confirmed=risk,
                                           limit=media_limit,offline=offline,mode=mode,brand_folder=brand_folder,on_event=on_event)
            inspect_output(base,approval[:16])
            job["video_sha256"]=receipt["sha256"]
            mark("finished","完成本機 MP4；仍待人工最終看片")
            return job
        except (PermissionError,ValueError) as exc:
            # Preserve approval state and checkpoint IDs; safe diagnostic for explicit retry.
            checkpoint(base,job,job["stage"],"操作停止："+error_location(exc))
            raise
        except Exception as exc:
            mark("interrupted","操作中斷："+type(exc).__name__+"；保留已完成素材與任務紀錄")
            return job


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    start=sub.add_parser("start",help="給定一個目標，開始自主製作")
    start.add_argument("--goal",default=GOAL)
    start.add_argument("--live",required=True,action="store_true")
    resume=sub.add_parser("resume",help="從已保存的任務繼續")
    resume.add_argument("job_id")
    modes=resume.add_mutually_exclusive_group(required=True)
    modes.add_argument("--live",action="store_true");modes.add_argument("--offline",action="store_true")
    resume.add_argument("--approve")
    resume.add_argument("--revise",help="人工退回理由：修正原任務分鏡並重新查證")
    for key in ("facts","language","risk"):
        resume.add_argument("--"+key,action="store_true")
    for command in (start,resume):
        command.add_argument("--draft",action="store_true",help="自主製作本機待審影片，不代表人工核准")
        command.add_argument("--max-calls",type=int,default=18,choices=range(1,19))
        command.add_argument("--max-media-calls",type=int,default=13,choices=range(1,14))
        command.add_argument("--mode",choices=["快速","標準","高畫質"],default="高畫質")
    status=sub.add_parser("status");status.add_argument("job_id")
    args=p.parse_args()
    try:
        if args.action=="status":
            job=load_job(BASE,args.job_id)
            print(json.dumps(job,ensure_ascii=False,indent=2));return 0
        from dotenv import load_dotenv
        load_dotenv(BASE/".env")
        offline=getattr(args,"offline",False)
        client=None
        if args.live:
            if not os.getenv("OPENAI_API_KEY","").strip():
                raise ValueError("未設定安全環境變數 OPENAI_API_KEY")
            from openai import OpenAI
            client=OpenAI(timeout=120,max_retries=0)
        from sqlite_source_registry import SQLiteSourceRegistry
        registry=SQLiteSourceRegistry()
        job=new_job(BASE,args.goal) if args.action=="start" else load_job(BASE,args.job_id)
        print("任務 ID："+job["job_id"],flush=True)
        result=advance(BASE,job["job_id"],client,registry,confirmed=True,live=args.live,offline=offline,
                       approval=getattr(args,"approve",None),facts=getattr(args,"facts",False),
                       language=getattr(args,"language",False),risk=getattr(args,"risk",False),
                       limit=args.max_calls,media_limit=args.max_media_calls,mode=args.mode,review_note=getattr(args,"revise",None),draft=args.draft)
        print(json.dumps({"job_id":result["job_id"],"stage":result["stage"],"package_id":result.get("package_id")},ensure_ascii=False))
        return 0 if result["stage"] in ("finished","awaiting_review","waiting_voice","draft_ready") else 2
    except (ValueError,PermissionError,OSError,KeyError) as exc:
        print("任務停止："+error_location(exc)+"；請查看任務紀錄及審核條件。")
        return 2


if __name__=="__main__":
    raise SystemExit(main())
