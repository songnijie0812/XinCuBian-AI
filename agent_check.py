"""One local entry point for Agent diagnostics and explicit task execution."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parent


def environment(base, emit=print):
    """No API requests, no secret values, no approval changes."""
    emit("[環境]")
    available = True
    for name in ("openai", "dotenv", "PIL", "imageio_ffmpeg", "reportlab"):
        present = importlib.util.find_spec(name) is not None
        emit(f"{name}: {'OK' if present else 'MISSING'}")
        available &= present
    key_present = bool(os.getenv("OPENAI_API_KEY", "").strip())
    if not key_present and importlib.util.find_spec("dotenv"):
        from dotenv import dotenv_values
        env_file = Path(base)/".env"
        if env_file.is_file() and not env_file.is_symlink():
            key_present = bool((dotenv_values(env_file).get("OPENAI_API_KEY") or "").strip())
    emit("API 金鑰設定: " + ("有（尚未測試連線）" if key_present else "未找到"))
    from media_engine import ffmpeg, font_path, vietnamese_font_path
    for label, check in (("FFmpeg", ffmpeg), ("中文字型", font_path), ("越南文字型", vietnamese_font_path)):
        try:
            ok = Path(check()).is_file()
        except (OSError, ValueError, RuntimeError, ImportError):
            ok = False
        emit(label + ": " + ("OK" if ok else "MISSING"))
        available &= ok
    return available and key_present


def list_jobs(base):
    from agent_job import JOB_ID, load_job
    jobs = []
    root = Path(base)/"data"/"agent_jobs"
    if root.is_symlink():
        raise ValueError("任務目錄不得為符號連結")
    for path in root.glob("*.json"):
        if not JOB_ID.fullmatch(path.stem) or path.is_symlink():
            continue
        try:
            row = load_job(base,path.stem)
            jobs.append((path.stat().st_mtime_ns,path.stem,row))
        except (ValueError,TypeError,OSError):
            continue
    return [row for _,_,row in sorted(jobs, key=lambda item:(item[0],item[1]),reverse=True)]


def clean(value, limit=250):
    return " ".join(str(value or "").split())[:limit]


def review_lines(label, report, emit):
    emit("[" + label + "]")
    for i, claim in enumerate(report.get("claims", []), 1):
        if not isinstance(claim, dict):
            continue
        refs = claim.get("evidence_ids")
        refs = refs if isinstance(refs, list) else []
        emit(f"{i}. [{clean(claim.get('status'),30) or '?'} / 證據 {len(refs)}] {clean(claim.get('claim'))}")
    for error in report.get("validation_errors", []):
        emit("錯誤：" + clean(error))
    for warning in report.get("review_warnings", [])[:6]:
        emit("待人工核對：" + clean(warning))


def inspect_job(base, job_id=None, emit=print):
    from agent_job import load_job
    from agent_dashboard_data import get_run, get_package
    from agent_production import file_digest, validate_package
    if job_id:
        job=load_job(base,job_id)
    else:
        jobs=list_jobs(base)
        if not jobs:
            emit("無已保存的任務。可使用 python agent_check.py start --live")
            return None
        job=jobs[0]
        emit("自動選擇最近更新的任務；指定其他任務請加 inspect 任務ID。")
    emit(f"[任務] {job['job_id']} | {job.get('stage')} | 修正 {job.get('repair_attempts',0)}/2")
    emit("目標：" + clean(job.get("goal")))
    if job.get("run_id"):
        run=get_run(base,job["run_id"])
        if file_digest(Path(base)/"data"/"agent_runs"/(job["run_id"]+".json"))!=job.get("run_sha256"):
            raise ValueError("原始任務紀錄雜湊不符")
        emit("主題：" + clean(run.get("topic")))
        emit(f"規劃呼叫：{run.get('api_calls','?')} | 原文：{len(run.get('evidence',[]))}")
        review_lines("原腳本主張（系統初篩，非人工核准）",run.get("report",{}),emit)
        for source in run.get("sources", [])[:5]:
            if isinstance(source,dict):
                from urllib.parse import urlsplit
                url=urlsplit(str(source.get("url","")))
                emit("來源：" + clean(url.hostname + url.path if url.hostname else "",160))
    if job.get("package_id"):
        package=get_package(base,job["package_id"])
        content=package["content"]
        if content.get("run_id")!=job.get("run_id"):
            raise ValueError("分鏡不屬於此任務")
        review_lines("最終分鏡主張",content.get("report",{}),emit)
        try:
            validate_package(package,job["package_id"])
            emit("分鏡驗證：通過；仍需人工核對")
        except (ValueError,TypeError,KeyError):
            emit("分鏡驗證：未通過，不進入製作")
        emit("分鏡 ID：" + job["package_id"])
        if job.get("stage")=="awaiting_review":
            emit("完整分鏡：data/agent_storyboards/"+job["package_id"]+".json")
    if job.get("stage")=="blocked" and job.get("repair_attempts",0)>=2:
        emit("已達修正上限；不會自動重跑。請先確認具體主張後再決定是否新建任務。")
    elif job.get("stage") in ("waiting_voice","interrupted","blocked"):
        emit("待前置問題處理後，明確執行：python agent_check.py resume "+job["job_id"]+" --live")
    elif job.get("stage")=="finished":
        emit("本機影片已標記完成；仍須看片核對。")
    return job


def show_review(base, job_id=None, emit=print):
    from agent_job import load_job
    from agent_dashboard_data import get_package, evidence_rows
    from agent_production import validate_package
    jobs=list_jobs(base) if not job_id else [load_job(base,job_id)]
    if not jobs or not jobs[0].get("package_id"):
        raise ValueError("尚無可讀分鏡")
    job=jobs[0]
    package=get_package(base,job["package_id"])
    content=validate_package(package,job["package_id"])
    emit("任務："+job["job_id"]+"｜"+job["stage"])
    for scene in content["plan"]["scenes"]:
        emit(f"第 {scene['id']} 幕｜{scene['speaker']}｜{content['plan']['voice_choices'][scene['speaker']]}")
        emit("越南語："+scene["dialogue"])
        emit("繁中："+scene["zh"])
        emit("畫面："+scene["visual"])
    review_lines("最終分鏡主張",content["report"],emit)
    for key, review in content["report"].get("reviews",{}).items():
        emit("品質 "+key+"："+str(review))
    for claim,refs in evidence_rows(content):
        emit("主張："+str(claim.get("claim","")))
        for ref in refs:
            emit("來源："+ref["url"])
            emit("原文："+ref["excerpt"])
    if job["stage"]=="draft_ready":
        emit("待審影片："+str(Path(base)/"outputs"/"agent_drafts"/job["package_id"]/"video.mp4"))
    emit("此報告為初篩資料，尚未人工確認。")
    return job


def produce(base, *, job_id=None, new=False):
    """Run or resume the local draft pipeline, without approval or release."""
    from agent_job import load_job
    jobs=list_jobs(base) if not job_id else [load_job(base,job_id)]
    if new and job_id:
        raise ValueError("新任務與指定任務不可同時使用")
    if new or not jobs:
        command=["start","--live","--draft"]
    else:
        job=jobs[0]
        command=["resume",job["job_id"],"--live","--draft"]
    return subprocess.call([sys.executable,str(Path(base)/"agent_job.py"),*command],cwd=base)


def weekly(base):
    """Idempotent weekly trigger; a persistent host must invoke this command."""
    from agent_job import new_job, load_job
    from agent_dashboard_data import week_key, read_object
    from agent_production import write_json
    base=Path(base)
    folder=base/"data"/"agent_weekly_runs"
    folder.mkdir(parents=True,exist_ok=True)
    record=folder/(week_key()+".json")
    lock=record.with_suffix(".lock")
    try:
        with lock.open("x",encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except FileExistsError:
        print("本週已有執行中的任務；不重複啟動")
        return 2
    try:
        if record.exists():
            job=load_job(base,read_object(record)["job_id"])
        else:
            job=new_job(base)
            write_json(record,{"job_id":job["job_id"]})
        if job["stage"] in ("draft_ready","finished","blocked","draft_blocked","waiting_voice"):
            print("本週任務："+job["job_id"]+"｜"+job["stage"]+"，不重複啟動")
            return 0 if job["stage"] in ("draft_ready","finished") else 2
        return produce(base,job_id=job["job_id"])
    finally:
        lock.unlink(missing_ok=True)


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    # Delegate only the existing local production commands. No generic shell execution.
    if argv and argv[0] in ("start","resume","status"):
        return subprocess.call([sys.executable,str(BASE/"agent_job.py"),*argv],cwd=BASE)
    if argv==["weekly","--live"]:
        try:
            return weekly(BASE)
        except (OSError,ValueError,TypeError,KeyError) as exc:
            print("週任務停止："+type(exc).__name__)
            return 2
    if argv and argv[0]=="produce":
        p=argparse.ArgumentParser(description="一鍵生成或續作本機待審影片")
        p.add_argument("job_id",nargs="?")
        p.add_argument("--live",required=True,action="store_true")
        p.add_argument("--new",action="store_true")
        args=p.parse_args(argv[1:])
        try:
            return produce(BASE,job_id=args.job_id,new=args.new)
        except (OSError,ValueError,TypeError,KeyError) as exc:
            print("任務停止："+type(exc).__name__)
            return 2
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",nargs="?",choices=("inspect","review"),default="inspect")
    p.add_argument("job_id",nargs="?")
    args=p.parse_args(argv)
    try:
        if args.command=="review":
            show_review(BASE,args.job_id)
        else:
            environment(BASE)
            inspect_job(BASE,args.job_id)
        print("本次診斷未呼叫 API。")
        return 0
    except (OSError,ValueError,TypeError,KeyError,ImportError) as exc:
        print("診斷中止："+type(exc).__name__+"；請確認依賴套件與任務檔案。")
        return 2


if __name__=="__main__":
    raise SystemExit(main())
