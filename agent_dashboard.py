"""Standalone local dashboard. Start: streamlit run agent_dashboard.py."""
from pathlib import Path
import streamlit as st
from agent_dashboard_data import (
    inventory, get_run, get_package, inspect_output, save_feedback, demo_run,
    evidence_rows, memory_summary, get_week_plan, save_week_plan, week_key, local_file,
    STATUS,
)
from agent_production import validate_package, validate_run, file_digest
from agent_policy import BASE, load_policy
from agent_reflection import LESSONS
from agent_brand import DEFAULT_DIR, approved_reference

st.set_page_config(page_title="新厝邊 AI｜營運中心",page_icon="🏡",layout="wide")
st.title("新厝邊 AI｜營運中心")
st.caption("XinCuBian · Người hàng xóm mới")
st.info("本機工作區｜不呼叫付費 API、不啟動排程、不執行外部發布。請勿部署成公開網站；使用者會看見此執行環境的本機紀錄。")

ACTION_LABELS={"select_topic":"選題","search":"搜尋與擷取","draft":"腳本規劃",
               "screen":"證據初篩","defer":"等待協助","stop":"停止","rejected":"拒絕操作"}
FEEDBACK_LABELS={"slow_intro":"開場吸引力不足","weak_ending":"結尾不夠明確",
                 "scene_repetition":"畫面重複","dialogue_too_long":"對白過長",
                 "timing_overrun":"影片節奏或長度異常","voice_mismatch":"角色與聲線不符",
                 "subtitle_readability":"字幕難以閱讀","character_drift":"角色外觀不一致",
                 "needs_language_review":"越南語需複核"}


def status(value):
    return STATUS.get(value, "尚未完成" if value=="incomplete" else "未確認狀態")


def evidence_view(content):
    report=content.get("report",{})
    st.subheader("事實主張與原文")
    for n,(claim,refs) in enumerate(evidence_rows(content),1):
        with st.expander(f"主張 {n}｜{str(claim.get('status','unknown'))}",expanded=False):
            st.text(str(claim.get("claim","")))
            st.caption("適用範圍及腳本位置")
            st.text(str(claim.get("scope",""))+"｜"+str(claim.get("location","")))
            for ref in refs:
                st.caption(str(ref.get("url","")))
                st.text("發布／更新："+str(ref.get("published_at") or ref.get("updated_at") or "未知"))
                st.text(str(ref.get("excerpt","")))
            if not refs:
                st.warning("沒有可配對的索引證據。")
    for key in ("validation_errors","review_warnings"):
        for message in report.get(key,[]):
            st.warning(str(message))
    for label,item in report.get("reviews",{}).items():
        if isinstance(item,dict):
            st.text(str(label)+"："+str(item.get("status"))+" — "+str(item.get("notes","")))
    st.caption("索引配對不代表事實、翻譯或現行有效性已經人工核對。")


def overview(data):
    st.subheader("本週企劃")
    c1,c2,c3=st.columns(3)
    real=[r for r in data["runs"] if not r["demo"]]
    c1.metric("正式任務紀錄",len(real))
    c2.metric("分鏡紀錄",len(data["packages"]))
    c3.metric("影音完成紀錄（未逐一驗證）",sum(o["status"]=="awaiting_final_video_review" for o in data["outputs"]))
    st.caption(f"臺灣時間 {week_key()}｜營運目標：每週 1 部。這不是已啟用的自動排程。")
    plan=get_week_plan(BASE)
    with st.form("weekly_plan"):
        topic=st.text_area("本週主題備忘",value=plan["topic"],max_chars=300)
        if st.form_submit_button("保存本週企劃",use_container_width=True):
            save_week_plan(BASE,topic)
            st.success("本週主題已保存；不會自動啟動 Agent。")
    st.subheader("最近的正式任務")
    if real:
        st.dataframe([{"主題":r["topic"],"狀態（紀錄）":status(r["status"]),"建立時間":r["created_at"]} for r in real[:10]],
                     use_container_width=True,hide_index=True)
    else:
        st.info("目前沒有正式任務紀錄。可在「Agent 任務」執行離線流程測試。")


def runs_view(data):
    st.subheader("Agent 任務")
    if st.button("執行離線流程測試（零 API）",use_container_width=True):
        path=demo_run(BASE)
        st.session_state["demo_notice"]=path.stem
        st.session_state["show_demo"]=True
        st.rerun()
    if st.session_state.get("demo_notice"):
        st.success("離線測試已完成："+st.session_state.pop("demo_notice"))
    show_demo=st.checkbox("顯示離線測試紀錄",key="show_demo")
    choices=[r for r in data["runs"] if show_demo or not r["demo"]]
    if not choices:
        st.info("沒有符合條件的任務。")
        return
    options={r["id"]:("【模擬】" if r["demo"] else "")+r["topic"]+" · "+r["id"] for r in choices}
    rid=st.selectbox("選擇任務",list(options),format_func=options.get)
    run=get_run(BASE,rid)
    st.text(str(run.get("topic","")))
    st.caption("狀態（紀錄）："+status(run.get("status"))+"｜API 呼叫紀錄："+str(run.get("api_calls",0)))
    if run.get("demo") is True:
        st.warning("固定測試資料，不是 GPT 推理，不可用於正式影片。")
    else:
        try:
            validate_run(run)
            st.success("儲存的腳本與證據索引初篩一致，仍需人工審核。")
        except (ValueError,TypeError,KeyError):
            st.warning("此任務尚未通過本機重新驗證。")
    for event in run.get("events",[]):
        if isinstance(event,dict):
            st.write(ACTION_LABELS.get(event.get("action"),"流程事件"))
            st.text(str(event.get("outcome","")))
    with st.expander("腳本"):
        st.text(str(run.get("draft","")))
    if not run.get("demo"):
        evidence_view(run)


def packages_view(data):
    st.subheader("分鏡與查證")
    if not data["packages"]:
        st.info("尚無正式分鏡包。")
        return
    options={p["id"]:p["topic"]+" · "+p["id"][:12] for p in data["packages"]}
    pid=st.selectbox("選擇分鏡",list(options),format_func=options.get)
    pkg=get_package(BASE,pid)
    content=pkg["content"]
    try:
        validate_package(pkg,pid)
        st.success("本機分鏡雜湊及初篩條件一致；尚未代替人工核准。")
    except (ValueError,TypeError,KeyError):
        st.warning("尚未符合製作條件。")
    st.caption("分鏡核對碼")
    st.code(pid,language=None)
    for scene in content.get("plan",{}).get("scenes",[]):
        with st.expander(f"第 {scene.get('id')} 幕｜{scene.get('start')}–{scene.get('end')} 秒"):
            st.text(str(scene.get("visual","")))
            st.text(str(scene.get("speaker",""))+"："+str(scene.get("dialogue","")))
            st.text(str(scene.get("zh","")))
    card=content.get("source_card")
    if card:
        st.caption("分鏡包指定片尾來源")
        st.text(str(card.get("url","")))
    evidence_view(content)


def outputs_view(data):
    st.subheader("歷史作品")
    if not data["outputs"]:
        st.info("目前沒有本機生成作品。")
        return
    options={o["id"]:o["id"]+" · "+status(o["status"]) for o in data["outputs"]}
    oid=st.selectbox("選擇作品",list(options),format_func=options.get)
    try:
        work=inspect_output(BASE,oid)
    except (OSError,ValueError,TypeError,KeyError):
        st.warning("作品未完成、缺少對應分鏡或完整性驗證失敗，暫不提供播放與回饋。")
        return
    st.text(str(work["package"]["content"].get("topic","")))
    st.caption("影片與分鏡紀錄一致｜待人工最終看片")
    st.metric("影片時長（製作紀錄）","%.1f 秒"%float(work["receipt"]["seconds"]))
    _,mid,_=st.columns([1,2,1])
    with mid:
        st.video(str(work["video"]))
    st.subheader("品質檢查")
    for w in work["quality"].get("warnings",[]):
        st.warning(str(w))
    if not work["quality"].get("warnings"):
        st.info("未偵測到機械式品質警告；不代表影片已驗收。")
    if work["receipt"].get("source_card_seconds"):
        st.caption("QR 片尾："+str(work["receipt"]["source_card_seconds"])+" 秒")
    with st.form("feedback_"+oid):
        codes=st.multiselect("這部作品需要改善什麼？",list(LESSONS),format_func=FEEDBACK_LABELS.get)
        confirmed=st.checkbox("我已實際觀看影片，確認這些是品質改善事項。")
        if st.form_submit_button("儲存改善記憶",use_container_width=True):
            save_feedback(BASE,oid,codes,confirmed=confirmed)
            st.success("回饋已儲存；不會改變事實審核或製作資格。")


def memory_view():
    st.subheader("品牌角色")
    brand=load_policy()["brand"]
    asset=local_file(BASE/Path(brand["reference_path"]).parent,Path(brand["reference_path"]).name)
    if file_digest(asset)==brand["reference_sha256"]:
        left,right=st.columns([1,2])
        with left:
            st.image(str(asset),use_container_width=True)
        with right:
            for role in brand["roles"]:
                st.markdown("**"+role["name"]+"｜"+role["name_zh"]+"**")
                st.text(role["personality"])
                st.caption("候選聲線："+role["voice_candidate"])
    try:
        if not (DEFAULT_DIR/"approved_voices.json").is_file():
            raise ValueError("未核准")
        binding,_=approved_reference()
        st.success("已存在本版角色的試聽核准聲線紀錄。")
        st.text(str(binding["voices"]))
    except (OSError,ValueError,TypeError):
        st.warning("聲線尚未試聽核准或紀錄無效。")
    for role in brand["roles"]:
        sample=BASE/"outputs"/"voice_preview"/(role["name"]+"_"+role["voice_candidate"]+".wav")
        if sample.is_file() and not sample.is_symlink():
            st.caption(role["name"]+"｜已存在的試聽素材")
            st.audio(str(sample))
    st.subheader("跨集改善記憶")
    rows=memory_summary(BASE)
    if rows:
        st.dataframe(rows,use_container_width=True,hide_index=True)
    else:
        st.info("尚無作品改善記憶。完成影片後可在「歷史作品」填寫回饋。")


page=st.radio("工作區",["營運總覽","Agent 任務","分鏡與查證","歷史作品","角色與記憶"],horizontal=True)
try:
    data=inventory(BASE)
    if data["errors"]:
        with st.expander("紀錄讀取提醒"):
            for error in data["errors"]:
                st.warning(error)
    if page=="營運總覽":
        overview(data)
    elif page=="Agent 任務":
        runs_view(data)
    elif page=="分鏡與查證":
        packages_view(data)
    elif page=="歷史作品":
        outputs_view(data)
    else:
        memory_view()
except (ValueError,OSError,KeyError,TypeError) as exc:
    st.error("本機資料讀取或驗證失敗："+type(exc).__name__)
