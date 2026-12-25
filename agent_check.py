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


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    # Delegate only the existing local production commands. No generic shell execution.
    if argv and argv[0] in ("start","resume","status"):
        return subprocess.call([sys.executable,str(BASE/"agent_job.py"),*argv],cwd=BASE)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",nargs="?",choices=("inspect",),default="inspect")
    p.add_argument("job_id",nargs="?")
    args=p.parse_args(argv)
    try:
        environment(BASE)
        inspect_job(BASE,args.job_id)
        print("本次診斷未呼叫 API。")
        return 0
    except (OSError,ValueError,TypeError,KeyError,ImportError) as exc:
        print("診斷中止："+type(exc).__name__+"；請確認依賴套件與任務檔案。")
        return 2


if __name__=="__main__":
    raise SystemExit(main())
