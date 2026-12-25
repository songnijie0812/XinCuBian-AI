"""Local inventory for the standalone Agent dashboard. No network or API actions."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from agent_core import Agent, save_run
from agent_production import digest, file_digest, validate_package, validate_run
from agent_reflection import LESSONS, remember
from evidence_engine import build_index

MAX_JSON = 16 * 1024 * 1024
MAX_RECORDS = 100
HEX64 = re.compile(r"[a-f0-9]{64}")
RUN_ID = re.compile(r"[a-f0-9]{12}")
FOLDER_ID = re.compile(r"[a-f0-9]{16}")
TZ = ZoneInfo("Asia/Taipei")
STATUS = {
    "awaiting_human_review":"待人工審核", "blocked":"初篩未通過",
    "deferred":"等待人工協助", "step_limit":"已達步數上限", "error":"執行中止",
    "awaiting_final_video_review":"待人工看片", "draft_video_ready":"待審草稿", "running":"執行中",
}


def read_object(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_JSON:
        raise ValueError("紀錄不存在、連結或超出大小上限")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("紀錄格式無效")
    return value


def local_file(folder, name):
    folder = Path(folder)
    path = folder / name
    if any(p.is_symlink() for p in (folder,*folder.parents)) or path.is_symlink() or not path.is_file():
        raise ValueError("素材不存在或不是一般檔案")
    return path


def _records(folder, pattern, name_re, errors):
    folder = Path(folder)
    if any(p.is_symlink() for p in (folder,*folder.parents)):
        errors.append(folder.name + "：略過符號連結")
        return
    paths = sorted(folder.glob(pattern), key=lambda p:p.name)
    candidates=[]
    for path in paths:
        try:
            if not name_re.fullmatch(path.stem) or path.is_symlink():
                continue
            candidates.append((path.stat().st_mtime, path))
        except OSError:
            errors.append(path.name + "：讀取失敗")
    for _, path in sorted(candidates, reverse=True)[:MAX_RECORDS]:
        try:
            yield path, read_object(path)
        except (OSError, ValueError, TypeError):
            errors.append(path.name + "：紀錄損壞或無法讀取")


def inventory(base):
    """List metadata only; selected records are explicitly revalidated before use."""
    base=Path(base)
    errors=[]
    runs=[]
    for path,row in _records(base/"data"/"agent_runs","*.json",RUN_ID,errors):
        if row.get("run_id") != path.stem or type(row.get("demo")) is not bool:
            errors.append(path.name+"：任務識別不符")
            continue
        runs.append({"id":path.stem,"topic":str(row.get("topic",""))[:300],
                     "created_at":str(row.get("created_at","")),"demo":row["demo"],
                     "status":str(row.get("status","unknown")),"api_calls":row.get("api_calls",0)})
    packages=[]
    for path,row in _records(base/"data"/"agent_storyboards","*.json",HEX64,errors):
        content=row.get("content")
        if not isinstance(content,dict) or row.get("sha256")!=path.stem or digest(content)!=path.stem:
            errors.append(path.name+"：分鏡雜湊不符")
            continue
        if content.get("demo") is not False:
            continue
        packages.append({"id":path.stem,"run_id":str(content.get("run_id","")),
                         "topic":str(content.get("topic",""))[:300],"status":str(content.get("status","unknown"))})
    outputs=[]
    root=base/"outputs"/"agent_reviewed"
    if any(p.is_symlink() for p in (root,*root.parents)):
        errors.append("作品目錄是符號連結，已略過")
    else:
        folders=[]
        for folder in root.iterdir() if root.is_dir() else ():
            if FOLDER_ID.fullmatch(folder.name) and folder.is_dir() and not folder.is_symlink():
                folders.append(folder)
        for folder in sorted(folders,key=lambda p:p.stat().st_mtime,reverse=True)[:MAX_RECORDS]:
            try:
                receipt=read_object(folder/"render_receipt.json")
                fingerprint=receipt.get("storyboard_sha256","")
                if not isinstance(fingerprint,str) or not HEX64.fullmatch(fingerprint) or fingerprint[:16]!=folder.name:
                    raise ValueError("作品識別不符")
                outputs.append({"id":folder.name,"package_id":fingerprint,
                                "seconds":receipt.get("seconds"),"status":receipt.get("status","unknown"),
                                "created_at":datetime.fromtimestamp((folder/"render_receipt.json").stat().st_mtime,TZ).isoformat()})
            except (OSError,ValueError,TypeError):
                # Missing receipts include in-progress or interrupted encodes, not completed work.
                outputs.append({"id":folder.name,"package_id":None,"seconds":None,"status":"incomplete","created_at":""})
    drafts=[]
    root=base/"outputs"/"agent_drafts"
    if any(p.is_symlink() for p in (root,*root.parents)):
        errors.append("草稿目錄是符號連結，已略過")
    elif root.is_dir():
        folders=[p for p in root.iterdir() if HEX64.fullmatch(p.name) and p.is_dir() and not p.is_symlink()]
        for folder in sorted(folders,key=lambda p:p.stat().st_mtime,reverse=True)[:MAX_RECORDS]:
            try:
                receipt=read_object(local_file(folder,"render_receipt.json"))
                if receipt.get("storyboard_sha256")!=folder.name or receipt.get("status")!="draft_video_ready" or receipt.get("human_confirmed") is not False:
                    raise ValueError("草稿紀錄不符")
                drafts.append({"id":folder.name,"seconds":receipt.get("seconds")})
            except (OSError,ValueError,TypeError):
                continue
    return {"runs":runs,"packages":packages,"outputs":outputs,"drafts":drafts,"errors":errors}


def get_run(base, run_id):
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("任務識別無效")
    row=read_object(local_file(Path(base)/"data"/"agent_runs",run_id+".json"))
    if row.get("run_id")!=run_id:
        raise ValueError("任務識別不符")
    return row


def get_package(base, package_id):
    if not HEX64.fullmatch(package_id):
        raise ValueError("分鏡識別無效")
    row=read_object(local_file(Path(base)/"data"/"agent_storyboards",package_id+".json"))
    if row.get("sha256")!=package_id or digest(row.get("content"))!=package_id:
        raise ValueError("分鏡雜湊不符")
    return row


def inspect_output(base, folder_id):
    if not FOLDER_ID.fullmatch(folder_id):
        raise ValueError("作品識別無效")
    folder=Path(base)/"outputs"/"agent_reviewed"/folder_id
    receipt=read_object(local_file(folder,"render_receipt.json"))
    package_id=receipt.get("storyboard_sha256","")
    if not isinstance(package_id,str) or package_id[:16]!=folder_id:
        raise ValueError("製作紀錄不符")
    package=get_package(base,package_id)
    validate_package(package,package_id)
    approval=read_object(local_file(folder,"approval.json"))
    if approval.get("sha256")!=package_id or approval.get("human_confirmed") is not True:
        raise ValueError("缺少本次分鏡人工製作紀錄")
    if receipt.get("status")!="awaiting_final_video_review" or receipt.get("video")!="video.mp4":
        raise ValueError("作品尚未完成")
    video=local_file(folder,"video.mp4")
    quality_path=local_file(folder,"quality_report.json")
    if file_digest(video)!=receipt.get("sha256") or file_digest(quality_path)!=receipt.get("quality_sha256"):
        raise ValueError("影片或品質紀錄已修改")
    if receipt.get("source_card_sha256"):
        if file_digest(local_file(folder,"source_card.png"))!=receipt["source_card_sha256"] or file_digest(local_file(folder,"source_card.json"))!=receipt.get("source_manifest_sha256"):
            raise ValueError("片尾來源素材已修改")
    return {"folder":folder,"receipt":receipt,"package":package,"video":video,
            "quality":read_object(quality_path)}


def inspect_draft(base, package_id):
    """Read-only preview, with a separate integrity and approval state from formal output."""
    if not HEX64.fullmatch(package_id):
        raise ValueError("草稿識別無效")
    folder=Path(base)/"outputs"/"agent_drafts"/package_id
    package=get_package(base,package_id)
    validate_package(package,package_id)
    receipt=read_object(local_file(folder,"render_receipt.json"))
    marker=read_object(local_file(folder,"draft.json"))
    if (receipt.get("storyboard_sha256")!=package_id or receipt.get("status")!="draft_video_ready"
        or receipt.get("human_confirmed") is not False or receipt.get("ready_for_upload") is not False
        or receipt.get("video")!="video.mp4" or marker.get("sha256")!=package_id
        or marker.get("human_confirmed") is not False or (folder/"approval.json").exists()):
        raise ValueError("草稿狀態或製作紀錄不符")
    video=local_file(folder,"video.mp4")
    quality_path=local_file(folder,"quality_report.json")
    if file_digest(video)!=receipt.get("sha256") or file_digest(quality_path)!=receipt.get("quality_sha256"):
        raise ValueError("草稿影音或品質紀錄已修改")
    if receipt.get("source_card_sha256"):
        if file_digest(local_file(folder,"source_card.png"))!=receipt["source_card_sha256"] or file_digest(local_file(folder,"source_card.json"))!=receipt.get("source_manifest_sha256"):
            raise ValueError("草稿片尾來源素材已修改")
    return {"folder":folder,"receipt":receipt,"package":package,"video":video,"quality":read_object(quality_path)}


def save_feedback(base,folder_id,codes,*,confirmed=False):
    if confirmed is not True:
        raise ValueError("須先確認已觀看影片")
    work=inspect_output(base,folder_id)
    return remember(work["folder"],memory=Path(base)/"data"/"agent_reflections",feedback=codes,confirmed=True)


def demo_run(base):
    from agent_cli import DemoPlanner,DemoSkills
    state=Agent(DemoPlanner(),DemoSkills(),max_steps=8).run()
    return save_run(state,Path(base)/"data"/"agent_runs",api_calls=0,demo=True)


def evidence_rows(content):
    """Rebuild reference snippets from indexed source text, never trust model citations."""
    index=build_index(content.get("evidence",[]),content.get("sources",[]))
    for claim in content.get("report",{}).get("claims",[]):
        if not isinstance(claim,dict):
            continue
        yield claim,[index[eid] for eid in claim.get("evidence_ids",[]) if isinstance(eid,str) and eid in index]


def memory_summary(base):
    counts=Counter()
    errors=[]
    for path,row in _records(Path(base)/"data"/"agent_reflections","*.json",HEX64,errors):
        if row.get("storyboard_sha256")!=path.stem:
            continue
        codes=set()
        for key in ("automatic","human"):
            vals=row.get(key,[])
            if isinstance(vals,list):
                codes.update(c for c in vals if isinstance(c,str) and c in LESSONS)
        counts.update(codes)
    return [{"改善方向":LESSONS[c],"作品數":n} for c,n in sorted(counts.items(),key=lambda i:(-i[1],i[0]))]


def week_key(now=None):
    now=now or datetime.now(TZ)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("需要時區")
    year,week,_=now.astimezone(TZ).isocalendar()
    return f"{year}-W{week:02d}"


def get_week_plan(base, now=None):
    root=Path(base)/"data"/"agent_weekly_plans"
    path=root/(week_key(now)+".json")
    if any(p.is_symlink() for p in (root,*root.parents)):
        raise ValueError("企劃目錄異常")
    if not path.exists():
        return {"week":week_key(now),"topic":""}
    row=read_object(path)
    if row.get("week")!=week_key(now) or not isinstance(row.get("topic"),str):
        raise ValueError("週企劃紀錄不符")
    return row


def save_week_plan(base, topic, now=None):
    from uuid import uuid4
    if not isinstance(topic,str) or not topic.strip() or len(topic)>300:
        raise ValueError("請輸入 1–300 字的主題")
    root=Path(base)/"data"/"agent_weekly_plans"
    get_week_plan(base,now)
    root.mkdir(parents=True,exist_ok=True)
    row={"week":week_key(now),"topic":topic.strip()}
    temp=root/(uuid4().hex+".tmp")
    temp.write_text(json.dumps(row,ensure_ascii=False),encoding="utf-8")
    temp.replace(root/(row["week"]+".json"))
    return row
