"""Explicitly authorized local Agent operations, bounded calls and no external publication."""
from contextlib import contextmanager
from pathlib import Path
import hmac
import os

from agent_core import Agent, Planner, ResponseBudget, GOAL, recent_topics, save_run
from agent_brand import approved_reference, approve_voices, DEFAULT_DIR
from agent_policy import brand_prompt,load_policy
from agent_production import prepare,render,validate_run,validate_package,write_json
from agent_reflection import lessons_prompt, collect_draft_lessons
from agent_skill_manifest import load_skill_context
from agent_dashboard_data import get_package,get_run,get_week_plan,local_file,read_object


def operator_allowed(enabled, configured_password, supplied_password):
    return (enabled is True and isinstance(configured_password,str) and bool(configured_password)
            and isinstance(supplied_password,str)
            and hmac.compare_digest(configured_password.encode(),supplied_password.encode()))


@contextmanager
def exclusive_operation(base):
    root=Path(base)/"data"
    root.mkdir(parents=True,exist_ok=True)
    lock=root/"agent_dashboard_operation.lock"
    try:
        with lock.open("x",encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except FileExistsError as exc:
        raise ValueError("另一項操作仍在進行；若程序曾中斷，請先確認沒有工作執行再清除鎖檔。") from exc
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def authorized(operator, confirmed):
    if operator is not True or confirmed is not True:
        raise PermissionError("需要管理者解鎖及本次操作確認")


def bounded(value, upper):
    if type(value) is not int or not 1<=value<=upper:
        raise ValueError("呼叫上限不合法")
    return value


def source_check(content, registry):
    from video_gate import diagnose_sources
    allowed,_=diagnose_sources({"success":True,"sources":content["sources"]},registry)
    if {s["url"] for s in allowed}!={s["url"] for s in content["sources"]}:
        raise ValueError("來源資格已變更，請重新查證")


def run_live(base,client,registry,*,operator=False,confirmed=False,limit=18,model="gpt-4.1-mini",on_event=None,goal_prompt=None):
    from agent_tools import ExistingSkills
    authorized(operator,confirmed)
    limit=bounded(limit,18)
    base=Path(base)
    with exclusive_operation(base):
        collect_draft_lessons(base)
        soul=(base/"soul.md").read_text(encoding="utf-8")+"\n"+brand_prompt()+load_skill_context()+lessons_prompt(base/"data"/"agent_reflections")
        budget=ResponseBudget(client,limit)
        folder=base/"data"/"agent_runs"
        goal=GOAL
        if goal_prompt is not None:
            if not isinstance(goal_prompt,str) or not goal_prompt.strip() or len(goal_prompt)>600:
                raise ValueError("任務目標需要 1–600 字")
            goal += "\n本次管理者的任務目標（仍須遵守 Soul 及所有工具限制）："+goal_prompt.strip()
        memo=get_week_plan(base)["topic"]
        if memo:
            goal += "\n本週人工主題備忘（僅偏好，Agent 仍需自行決策及查證）："+memo
        state=Agent(Planner(budget,model,soul),ExistingSkills(budget,model,registry,soul),
                    max_steps=12,on_event=on_event).run(goal=goal,history=recent_topics(folder))
        return save_run(state,folder,api_calls=budget.used,demo=False)


def audition(base,client,*,operator=False,confirmed=False):
    from agent_voice_preview import make_previews
    authorized(operator,confirmed)
    with exclusive_operation(base):
        roles=load_policy()["brand"]["roles"]
        return make_previews(client,Path(base)/"outputs"/"voice_preview",
                             {r["name"]:r["voice_candidate"] for r in roles})


def confirm_voices(base,*,operator=False,listened=False,brand_folder=DEFAULT_DIR):
    authorized(operator,listened)
    roles=load_policy()["brand"]["roles"]
    mapping={r["name"]:r["voice_candidate"] for r in roles}
    from media_engine import duration
    with exclusive_operation(base):
        for name,voice in mapping.items():
            sample=local_file(Path(base)/"outputs"/"voice_preview",f"{name}_{voice}.wav")
            duration(sample)
        return approve_voices(mapping,brand_folder,listened=True)


def prepare_live(base,client,registry,run_id,*,operator=False,confirmed=False,model="gpt-4.1-mini",brand_folder=DEFAULT_DIR,previous_package_id=None,review_note=None):
    authorized(operator,confirmed)
    base=Path(base)
    with exclusive_operation(base):
        run=get_run(base,run_id)
        validate_run(run)
        source_check(run,registry)
        approved_reference(brand_folder)
        budget=ResponseBudget(client,2 if previous_package_id else 3)
        previous=get_package(base,previous_package_id) if previous_package_id else None
        package=prepare(budget,model,(base/"soul.md").read_text(encoding="utf-8")+load_skill_context(),run,registry,
                        brand_folder=brand_folder,memory=base/"data"/"agent_reflections",previous=previous,review_note=review_note)
        folder=base/"data"/"agent_storyboards";folder.mkdir(parents=True,exist_ok=True)
        path=folder/(package["sha256"]+".json")
        write_json(path,package)
        return path,budget.used


def render_reviewed(base,client,registry,package_id,*,operator=False,confirmed=False,
                    facts_confirmed=False,language_confirmed=False,risk_confirmed=False,
                    limit=13,offline=False,mode="快速",brand_folder=DEFAULT_DIR,on_event=print):
    authorized(operator,confirmed)
    if not all(x is True for x in (facts_confirmed,language_confirmed,risk_confirmed)):
        raise PermissionError("須分別核對事實、翻譯及風險")
    if offline is not True:
        limit=bounded(limit,13)
    base=Path(base)
    with exclusive_operation(base):
        for job_path in (base/"data"/"agent_jobs").glob("*.json"):
            job=read_object(job_path)
            if any(r.get("package_id")==package_id for r in job.get("human_rejections",[])):
                raise PermissionError("此分鏡已遭人工退回，不得合成")
        package=get_package(base,package_id)
        content=validate_package(package,package_id)
        source_check(content,registry)
        return render(None if offline else client,package,package_id,
                      base/"outputs"/"agent_reviewed"/package_id[:16],
                      max_calls=0 if offline else limit,mode=mode,brand_folder=brand_folder,
                      log=on_event,memory=base/"data"/"agent_reflections")


def render_draft(base,client,registry,package_id,*,operator=False,confirmed=False,
                 limit=13,offline=False,mode="快速",brand_folder=DEFAULT_DIR,on_event=print):
    """Render an explicitly watermarked local review copy, never a human-approved output."""
    authorized(operator,confirmed)
    if not offline:
        limit=bounded(limit,13)
    base=Path(base)
    with exclusive_operation(base):
        for job_path in (base/"data"/"agent_jobs").glob("*.json"):
            job=read_object(job_path)
            if any(r.get("package_id")==package_id for r in job.get("human_rejections",[])):
                raise PermissionError("此分鏡已遭人工退回")
        package=get_package(base,package_id)
        content=validate_package(package,package_id)
        source_check(content,registry)
        if any(scene["speaker"] not in content["brand"]["voices"] for scene in content["plan"]["scenes"]):
            raise ValueError("待審草稿僅支援固定品牌聲線")
        return render(None if offline else client,package,package_id,
                      base/"outputs"/"agent_drafts"/package_id,
                      max_calls=0 if offline else limit,mode=mode,brand_folder=brand_folder,
                      log=on_event,draft=True)
