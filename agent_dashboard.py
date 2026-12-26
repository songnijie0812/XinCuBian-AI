"""Standalone local dashboard. Start: streamlit run agent_dashboard.py."""
from pathlib import Path
import os
import streamlit as st
from agent_dashboard_data import (
    inventory, get_run, get_package, inspect_output, inspect_draft, save_feedback, demo_run,
    evidence_rows, memory_summary, get_week_plan, save_week_plan, week_key, local_file,
    STATUS,
)
from agent_production import validate_package, validate_run, file_digest
from agent_policy import BASE, load_policy
from agent_reflection import LESSONS
from agent_brand import DEFAULT_DIR, approved_reference
from agent_dashboard_actions import (operator_allowed,run_live,audition,confirm_voices,prepare_live,render_reviewed)

def render_dashboard(*, embedded=False, existing_registry=None):
    if not embedded:
        st.set_page_config(page_title="新厝邊 AI｜營運中心",page_icon="🏡",layout="wide")
    st.title("新厝邊 AI｜營運中心")
    st.caption("XinCuBian · Người hàng xóm mới")
    st.info("私人工作區｜預設離線。付費操作需管理者解鎖及逐次確認；不啟動排程或外部發布。請勿部署成公開網站。")

    def configured(name):
        value=os.environ.get(name,"")
        if value:
            return value
        try:
            return str(st.secrets.get(name,""))
        except Exception:
            return ""

    # Deliberately opt-in; never infer authorization merely because a key exists.
    from dotenv import load_dotenv
    load_dotenv(BASE/".env")
    live_setting=configured("NEW_NEIGHBOR_ENABLE_LIVE_DASHBOARD").strip()
    live_enabled=(live_setting=="1" or (embedded and live_setting!="0"))
    password_config=configured("NEW_NEIGHBOR_ADMIN_PASSWORD").strip()
    with st.sidebar:
        st.header("管理者操作")
        if live_enabled:
            password=st.text_input("管理者密碼",type="password",key="agent_dashboard_operator_password")
            operator=operator_allowed(True,password_config,password)
            st.caption("已解鎖本次操作" if operator else "尚未解鎖")
        else:
            operator=False
            st.caption("離線模式；正式操作未啟用")
        st.caption("API 設定："+("已配置" if configured("OPENAI_API_KEY") else "未配置"))
    if embedded and not operator:
        if not password_config:
            st.warning("尚未設定既有管理者密碼（NEW_NEIGHBOR_ADMIN_PASSWORD），請設定後再使用 Agent 營運中心。")
        else:
            st.info("請輸入原本的管理者密碼，解鎖本機紀錄及正式 Agent 操作。")
        return

    def client():
        from openai import OpenAI
        key=configured("OPENAI_API_KEY").strip()
        if not key:
            raise ValueError("尚未設定 API Key")
        return OpenAI(api_key=key,timeout=120,max_retries=0)

    def registry():
        from sqlite_source_registry import SQLiteSourceRegistry
        return existing_registry if existing_registry is not None else SQLiteSourceRegistry()

    def perform(action):
        try:
            with st.spinner("處理中，請等候完成…"):
                action()
        except (ValueError,PermissionError):
            st.error("未符合前置條件或操作已停止；請核對設定、審核及素材。")
        except Exception as exc:
            st.error("操作已停止："+type(exc).__name__+"；已完成素材保留。")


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
        st.caption(f"臺灣時間 {week_key()}｜營運目標：每日 1 部待審影片（09:00）。常駐排程需另行部署。")
        if operator:
            from agent_scheduler import status as schedule_status
            st.subheader("今日排程實際紀錄")
            messages=[]
            try:
                schedule_status(BASE,emit=messages.append)
                st.text("\n".join(messages))
            except (OSError,ValueError,TypeError,KeyError):
                st.warning("排程紀錄無法驗證；未呼叫 API。")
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
        if operator:
            from agent_job import new_job, advance
            from agent_check import list_jobs
            with st.form("autonomous_draft"):
                st.caption("自動選題、查證、修正與生成待審 MP4；不代替人工核准。")
                start_new=st.checkbox("建立新任務（不勾選則續接最近任務）")
                allow=st.checkbox("確認本次製作可能產生 API 費用。")
                if st.form_submit_button("一鍵製作待審影片",use_container_width=True):
                    def execute_draft():
                        if not allow:
                            raise PermissionError()
                        jobs=list_jobs(BASE)
                        job=new_job(BASE) if start_new or not jobs else jobs[0]
                        events=st.empty()
                        result=advance(BASE,job["job_id"],client(),registry(),confirmed=True,live=True,draft=True,
                                       on_event=events.text)
                        if result["stage"]=="draft_ready":
                            st.success("待審影片已完成，請至「待審影片」觀看。")
                        else:
                            st.warning("任務狀態："+result["stage"]+"；已保存進度。")
                    perform(execute_draft)
        if operator:
            with st.form("run_live"):
                limit=st.slider("本次 GPT 呼叫上限",1,18,18)
                consent=st.checkbox("同意本次自主選題、搜尋、腳本與查證，可能產生 API 費用。")
                if st.form_submit_button("啟動正式 Agent",use_container_width=True):
                    def execute():
                        if not consent:
                            raise PermissionError()
                        stage=st.empty()
                        path=run_live(BASE,client(),registry(),operator=operator,confirmed=consent,limit=limit,
                                      on_event=lambda e:stage.text(str(e["action"])+"："+str(e["outcome"])))
                        st.session_state["live_notice"]=path.stem
                        st.rerun()
                    perform(execute)
        if st.session_state.get("live_notice"):
            st.success("正式任務已結束："+st.session_state.pop("live_notice"))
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
            if operator:
                with st.form("prepare_"+rid):
                    consent=st.checkbox("已閱讀此初稿，要求轉成正式分鏡並再次查證（最多 2 次 GPT 呼叫）。")
                    if st.form_submit_button("規劃分鏡",use_container_width=True):
                        def execute():
                            if not consent:
                                raise PermissionError()
                            path,used=prepare_live(BASE,client(),registry(),rid,operator=operator,confirmed=consent)
                            st.success("分鏡已保存："+path.stem[:12]+"｜API 次數："+str(used)+"。請到分鏡與查證工作區。")
                        perform(execute)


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
        if operator:
            with st.form("render_"+pid):
                st.caption("核准僅限目前這份分鏡和證據；完成後仍須人工看片。")
                facts=st.checkbox("已逐條核對官方原文、適用對象及現行有效性。")
                language=st.checkbox("已核對越南語、繁中翻譯與角色聲線。")
                risk=st.checkbox("已核對風險、文化尊重及不保證結果。")
                mode=st.selectbox("影片畫質",["快速","標準","高畫質"])
                offline=st.checkbox("僅使用已有素材離線重編碼")
                limit=st.slider("本次圖片／語音呼叫上限",1,13,13)
                consent=st.checkbox("同意製作目前分鏡；非離線操作可能產生 API 費用。")
                if st.form_submit_button("生成或重新合成 MP4",use_container_width=True):
                    def execute():
                        if not all((facts,language,risk,consent)):
                            raise PermissionError()
                        progress=st.empty()
                        output,receipt=render_reviewed(BASE,None if offline else client(),registry(),pid,
                            operator=operator,confirmed=consent,facts_confirmed=facts,language_confirmed=language,
                            risk_confirmed=risk,limit=limit,offline=offline,mode=mode,on_event=progress.text)
                        st.success("影片已完成："+str(round(receipt["seconds"],1))+"秒；到歷史作品看片。")
                    perform(execute)


    def draft_view(data):
        st.subheader("待審影片")
        drafts=data.get("drafts",[])
        if not drafts:
            st.info("尚無已完成的本機待審影片。")
            return
        options={p["id"]:p["id"][:12]+" · "+str(p.get("seconds",""))+" 秒" for p in drafts}
        pid=st.selectbox("選擇待審影片",list(options),format_func=options.get)
        try:
            work=inspect_draft(BASE,pid)
        except (OSError,ValueError,TypeError,KeyError):
            st.warning("草稿完整性驗證失敗，暫不提供播放。")
            return
        st.warning("待審草稿：尚未人工確認事實、翻譯及影音品質")
        st.text(str(work["package"]["content"].get("topic","")))
        st.metric("影片時長","%.1f 秒"%float(work["receipt"]["seconds"]))
        _,mid,_=st.columns([1,2,1])
        with mid:
            st.video(str(work["video"]))
        for w in work["quality"].get("warnings",[]):
            st.warning(str(w))
        evidence_view(work["package"]["content"])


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
        if operator:
            with st.form("audition"):
                consent=st.checkbox("同意產生兩位角色試聽音檔（最多 2 次配音請求）。")
                if st.form_submit_button("產生缺少的試聽素材",use_container_width=True):
                    def execute():
                        if not consent:
                            raise PermissionError()
                        audition(BASE,client(),operator=operator,confirmed=consent)
                        st.rerun()
                    perform(execute)
            if not (DEFAULT_DIR/"approved_voices.json").exists():
                with st.form("voice_approval"):
                    listened=st.checkbox("已實際試聽 Mai 與 Minh，確認兩個聲音均適合指定角色。")
                    if st.form_submit_button("核准本版聲線",use_container_width=True):
                        def execute():
                            confirm_voices(BASE,operator=operator,listened=listened)
                            st.rerun()
                        perform(execute)
        st.subheader("跨集改善記憶")
        rows=memory_summary(BASE)
        if rows:
            st.dataframe(rows,use_container_width=True,hide_index=True)
        else:
            st.info("尚無作品改善記憶。完成影片後可在「歷史作品」填寫回饋。")


    page=st.radio("工作區",["營運總覽","Agent 任務","分鏡與查證","待審影片","歷史作品","角色與記憶"],horizontal=True,key="agent_dashboard_page")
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
        elif page=="待審影片":
            draft_view(data)
        elif page=="歷史作品":
            outputs_view(data)
        else:
            memory_view()
    except (ValueError,OSError,KeyError,TypeError) as exc:
        st.error("本機資料讀取或驗證失敗："+type(exc).__name__)


if __name__=="__main__":
    render_dashboard()
