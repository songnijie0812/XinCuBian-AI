
import os
import hmac
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI

from tools.official_search import search_official
from source_manager import classify_source, canonicalize_url
from sqlite_source_registry import SQLiteSourceRegistry
from conflict_detector import compare_claims
from video_studio import render_video_studio
from visual_studio import render_visual_studio

# ==========================================
# 1. 基礎設定
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
VERSION = "v0.5.1-fast"
MODEL = "gpt-4.1-mini"

st.set_page_config(
    page_title="新厝邊 AI",
    page_icon="🏡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# 2. API 與 Agent Soul
# ==========================================

load_dotenv(BASE_DIR / ".env")

api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    try:
        api_key = st.secrets.get("OPENAI_API_KEY", "")
    except Exception:
        api_key = ""

api_key = str(api_key).strip()

if not api_key:
    st.error("找不到 API Key，請檢查雲端 Secrets 設定。")
    st.stop()

client = OpenAI(api_key=api_key)

soul_path = BASE_DIR / "soul.md"

if not soul_path.exists():
    st.error("找不到 soul.md 檔案。")
    st.stop()

soul = soul_path.read_text(encoding="utf-8")

# 來源登錄檔：與 search_integration.py 使用相同的本機 JSON 路徑。
DATABASE_PATH = Path(os.getenv("NEW_NEIGHBOR_DB_PATH", str(BASE_DIR / "data" / "new_neighbor.db")))
source_registry = SQLiteSourceRegistry(str(DATABASE_PATH))


def get_admin_password():
    """從環境變數或 Streamlit secrets 取得管理者密碼；不提供預設密碼。"""
    password = os.getenv("NEW_NEIGHBOR_ADMIN_PASSWORD", "").strip()
    if password:
        return password
    try:
        return str(st.secrets.get("NEW_NEIGHBOR_ADMIN_PASSWORD", "")).strip()
    except Exception:
        return ""


def get_admin_actor():
    actor = os.getenv("NEW_NEIGHBOR_ADMIN_NAME", "").strip()
    if actor:
        return actor
    try:
        return str(st.secrets.get("NEW_NEIGHBOR_ADMIN_NAME", "admin")).strip() or "admin"
    except Exception:
        return "admin"


def get_conflict_source_meta(url):
    """
    優先沿用本次搜尋已計算的動態議題權重。
    若網址不是本次搜尋結果，僅顯示網域分類，不假裝有動態文章權重。
    """
    target = canonicalize_url(url)
    current_result = st.session_state.get("search_result") or {}
    for source in current_result.get("sources", []):
        if canonicalize_url(source.get("url", "")) == target and target:
            return {
                "category": source.get("category", "unknown"),
                "weight": source.get("weight", 0),
                "verified": source.get("verified", False),
                "weight_source": "本次搜尋的議題動態排序",
            }
    meta = classify_source(url)
    meta["weight_source"] = "未匹配本次搜尋結果；網域分類器不提供文章動態權重"
    return meta



# ==========================================
# 3. UI 介面設計
# ==========================================

st.markdown("""
<style>

/* 整體配色 */
.stApp {
    background-color: #F8F6F0;
    color: #172C24;
}

/* 主畫面文字 */
[data-testid="stMain"] p,
[data-testid="stMain"] label,
[data-testid="stMain"] li {
    color: #172C24;
}

/* 側邊欄 */
[data-testid="stSidebar"] {
    background-color: #E4EBE2;
    border-right: 1px solid #B8C8BA;
}

/* 側邊欄文字 */
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] small,
[data-testid="stSidebar"] span {
    color: #172C24 !important;
}

/* 標題 */
h1, h2, h3, h4 {
    color: #174B36 !important;
    font-weight: 700 !important;
}

/* 輸入框 */
input, textarea {
    background-color: #FFFFFF !important;
    color: #172C24 !important;
    caret-color: #174B36 !important;
}

/* 提示文字 */
input::placeholder,
textarea::placeholder {
    color: #596B61 !important;
    opacity: 1 !important;
}

/* 下拉選單 */
[data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    color: #172C24 !important;
}

[data-baseweb="select"] span {
    color: #172C24 !important;
}

[data-baseweb="select"] svg {
    fill: #174B36 !important;
}

/* 按鈕 */
.stButton > button {
    background-color: #174B36 !important;
    color: #FFFFFF !important;
    border: 1px solid #174B36 !important;
    border-radius: 10px;
    font-weight: 600;
    min-height: 44px;
    width: 100%;
    transition: 0.2s ease;
}

.stButton > button p,
.stButton > button span {
    color: #FFFFFF !important;
}

.stButton > button:hover {
    background-color: #246849 !important;
    border-color: #246849 !important;
}

/* 聊天訊息 */
[data-testid="stChatMessage"] {
    background-color: #FFFFFF;
    color: #172C24;
    border: 1px solid #D5DED5;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 12px;
}

[data-testid="stChatMessage"] p,
[data-testid="stChatMessage"] li {
    color: #172C24 !important;
    line-height: 1.8;
}

/* 聊天輸入框 */
[data-testid="stChatInput"] {
    background-color: #FFFFFF !important;
    border-radius: 12px;
}

/* 底部區域 */
[data-testid="stBottomBlockContainer"] {
    background-color: #F8F6F0;
}

/* 數據指標 */
[data-testid="stMetric"] {
    background-color: #FFFFFF;
    border: 1px solid #D5DED5;
    border-radius: 14px;
    padding: 18px;
    min-height: 110px;
}

[data-testid="stMetricLabel"] p {
    color: #40574B !important;
    font-weight: 500;
}

[data-testid="stMetricValue"] {
    color: #174B36 !important;
    font-weight: 700;
}

/* 輔助文字 */
[data-testid="stCaptionContainer"] p {
    color: #40574B !important;
}

/* 分隔線 */
hr {
    border-color: #B8C8BA !important;
}

/* 品牌標語 */
.brand-subtitle {
    color: #174B36;
    font-size: 24px;
    font-weight: 600;
    margin-bottom: 6px;
}

.brand-vietnamese {
    color: #40574B;
    font-size: 15px;
    margin-bottom: 25px;
}

/* 系統狀態 */
.status-ready {
    background-color: #D1E7D6;
    color: #174B36;
    border-left: 4px solid #174B36;
    border-radius: 6px;
    padding: 12px;
    margin-bottom: 10px;
    font-size: 14px;
    font-weight: 500;
}

.status-pending {
    background-color: #F5E8D2;
    color: #70451B;
    border-left: 4px solid #A86A28;
    border-radius: 6px;
    padding: 12px;
    margin-bottom: 10px;
    font-size: 14px;
    font-weight: 500;
}

/* 頁首 */
[data-testid="stHeader"] {
    background-color: #F8F6F0;
}

/* 連結 */
a {
    color: #174B36 !important;
    text-decoration: underline;
}

</style>
""", unsafe_allow_html=True)

# ==========================================
# Agent 營運中心（保留原本工作室）
# ==========================================
with st.sidebar:
    workspace = st.radio("切換工作區", ["原本工作室", "Agent 營運中心"], key="workspace_route")
if workspace == "Agent 營運中心":
    from agent_dashboard import render_dashboard
    render_dashboard(embedded=True, existing_registry=source_registry)
    st.stop()

# ==========================================
# 4. 初始化 Session State
# ==========================================

if "messages" not in st.session_state:
    st.session_state.messages = []

if "api_calls" not in st.session_state:
    st.session_state.api_calls = 0

if "input_tokens" not in st.session_state:
    st.session_state.input_tokens = 0

if "output_tokens" not in st.session_state:
    st.session_state.output_tokens = 0

if "search_result" not in st.session_state:
    st.session_state.search_result = None

if "search_error" not in st.session_state:
    st.session_state.search_error = None

if "conflict_result" not in st.session_state:
    st.session_state.conflict_result = None

# ==========================================
# 5. 側邊欄
# ==========================================

with st.sidebar:

    st.title("🏡 新厝邊")

    st.caption(
        "XinCuBian AI · Người hàng xóm mới"
    )

    st.divider()

    st.subheader("📋 專案設定")

    topic = st.text_input(
        "影片主題",
        placeholder="例如：如何搭乘公車"
    )

    reference = st.text_area(
        "參考資料",
        placeholder="輸入官方資料、網址或相關說明",
        height=180
    )

    duration = st.selectbox(
        "預計影片長度",
        ["30 秒", "1 分鐘", "2 分鐘", "3 分鐘"]
    )

    language = st.selectbox(
        "輸出語言",
        [
            "繁體中文＋越南語",
            "繁體中文",
            "越南語"
        ]
    )

    st.divider()

    st.subheader("⚙️ 系統狀態")

    st.markdown("""
    <div class="status-ready">
        ✓ API Client 已初始化
    </div>

    <div class="status-ready">
        ✓ Agent Soul 已載入
    </div>

    <div class="status-ready">
        ✓ 短期對話記憶
    </div>

    <div class="status-ready">
        ✓ 智慧資訊搜尋與來源權重排序
    </div>

    <div class="status-ready">
        ✓ 動態來源管理與衝突分析
    </div>

    <div class="status-ready">
        ✓ 官方證據檢索與事實主張檢查
    </div>

    <div class="status-ready">
        ✓ 中越雙語腳本與分鏡生成
    </div>

    <div class="status-ready">
        ✓ 人工審核與內容修正
    </div>

    <div class="status-ready">
        ✓ 長期角色記憶與角色重用
    </div>

    <div class="status-ready">
        ✓ AI 圖片、越南語配音與 MP4 合成已整合
    </div>

    <div class="status-pending">
        ○ 雲端影音功能待完整驗收
    </div>

    <div class="status-pending">
        ○ 完整向量 RAG 知識庫待擴充
    </div>
    """, unsafe_allow_html=True)

    st.divider()

    st.subheader("📊 API 使用紀錄")

    st.write(
        f"成功請求次數：{st.session_state.api_calls}"
    )

    st.write(
        f"輸入 Tokens：{st.session_state.input_tokens:,}"
    )

    st.write(
        f"輸出 Tokens：{st.session_state.output_tokens:,}"
    )

    st.caption("僅統計目前工作階段的成功請求。")

    st.divider()

    if st.button("🗑️ 清除對話紀錄"):
        st.session_state.messages = []
        st.rerun()

    st.caption(f"新厝邊 AI · {VERSION}")

# ==========================================
# 6. 主畫面
# ==========================================

st.title("🏡 新厝邊 AI 工作台")

st.markdown("""
<div class="brand-subtitle">
    讓生活資訊跨越語言的距離
</div>

<div class="brand-vietnamese">
    Kết nối thông tin, vượt qua rào cản ngôn ngữ.
</div>
""", unsafe_allow_html=True)

col1, col2, col3 = st.columns(3)

with col1:
    st.metric("系統版本", VERSION)

with col2:
    st.metric("支援語言", "中文 / 越文")

with col3:
    st.metric("審核模式", "人工確認")

st.divider()

# ==========================================
# 7. 多元資料搜尋與來源查證中心
# ==========================================

st.subheader("🔎 多元資料搜尋與來源查證中心")

st.caption(
    "依問題性質搜尋政府官方資料、公共及深度調查媒體、"
    "學術研究及其他新聞來源。來源權重代表檢索優先級，"
    "不代表單篇內容已完成事實查證。"
)

with st.form("official_search_form"):
    search_query = st.text_input(
        "查證主題",
        placeholder="例如：越南籍新住民如何申請全民健保？"
    )
    search_submitted = st.form_submit_button(
        "🔎 搜尋多元資料",
        use_container_width=True
    )

if search_submitted:
    if not search_query.strip():
        st.warning("請先輸入想查證的主題。")
    else:
        st.session_state.search_result = None
        st.session_state.search_error = None
        st.session_state.conflict_result = None

        with st.spinner("新厝邊正在搜尋並整理不同類型的資料來源..."):
            try:
                search_result = search_official(
                    client=client,
                    query=search_query.strip(),
                    model=MODEL
                )

                st.session_state.search_result = search_result
                st.session_state.api_calls += 1

                usage = search_result.get("usage", {})
                st.session_state.input_tokens += (
                    usage.get("input_tokens", 0) or 0
                )
                st.session_state.output_tokens += (
                    usage.get("output_tokens", 0) or 0
                )

            except Exception as e:
                st.session_state.search_error = (
                    f"{type(e).__name__}: {str(e)}"
                )
                print("Search Error:", type(e).__name__, str(e))

if st.session_state.search_error:
    st.error("資料搜尋失敗，請檢查 API 權限、網路或帳戶額度。")
    with st.expander("查看錯誤詳情"):
        st.code(st.session_state.search_error)

if st.session_state.search_result:
    result = st.session_state.search_result
    sources = result.get("sources", [])
    summary = result.get("source_summary", {})

    st.markdown("### 搜尋結果")

    if result.get("success"):
        st.success(
            f"搜尋已完成，取得 {len(sources)} 個可用來源，"
            "並已依來源權重排序。"
        )
    else:
        st.warning(
            result.get(
                "warning",
                "未取得可用來源；請勿將本次內容視為已完成查證。"
            )
        )

    if result.get("answer"):
        st.markdown(result["answer"])

    st.markdown("#### 來源類型統計")
    metric_cols = st.columns(5)
    metric_items = [
        ("政府官方", "official"),
        ("公共／深度媒體", "quality_media"),
        ("學術研究", "academic"),
        ("一般新聞", "general_media"),
        ("未知來源", "unknown"),
    ]
    for col, (label, key) in zip(metric_cols, metric_items):
        with col:
            st.metric(label, summary.get(key, 0))

    st.markdown("#### 來源清單（依權重排序）")
    if sources:
        for index, source in enumerate(sources, 1):
            title = source.get("title") or "未命名來源"
            url = source.get("url") or ""
            category = source.get("name") or source.get("category") or "未知來源"
            weight = source.get("weight", 0)
            verified = source.get("verified", False)

            with st.container(border=True):
                left, right = st.columns([5, 1])
                with left:
                    st.markdown(f"**{index}. [{title}]({url})**")
                    st.caption(
                        f"來源類別：{category}｜"
                        f"網域分類：{'已分類' if verified else '尚未分類'}"
                    )
                with right:
                    st.metric("權重", weight)
    else:
        st.info("目前沒有取得可用的 HTTPS 來源。")

    st.info(
        result.get(
            "warning",
            "來源排序僅供參考；正式使用前仍須核對原文、發布日期及適用條件。"
        )
    )

# ==========================================
# 7.4 影片創作中心（STEP 12.2）
# ==========================================

render_video_studio(
    client=client,
    model=MODEL,
    search_result=st.session_state.search_result,
    search_fn=search_official,
    registry=source_registry,
    soul=soul,
)

render_visual_studio(client, MODEL, BASE_DIR, soul=soul)

st.divider()


# ==========================================
# 7.5 管理者來源審核中心
# ==========================================

st.divider()
st.subheader("🛡️ 管理者來源審核中心")
st.caption(
    "新發現的網域會先列為待審核。AI 分類僅供參考，"
    "必須由管理者核准後才會套用正式來源分類。"
)

with st.expander("開啟管理者功能", expanded=False):
    configured_admin_password = get_admin_password()

    if not configured_admin_password:
        st.warning(
            "管理者功能尚未啟用。請先設定環境變數 "
            "NEW_NEIGHBOR_ADMIN_PASSWORD，再重新啟動 Streamlit。"
        )
        st.code(
            '$env:NEW_NEIGHBOR_ADMIN_PASSWORD="請設定一組強密碼"\n'
            'python -m streamlit run app.py',
            language="powershell",
        )
    else:
        if "admin_authenticated" not in st.session_state:
            st.session_state.admin_authenticated = False

        if not st.session_state.admin_authenticated:
            with st.form("admin_login_form"):
                admin_password_input = st.text_input(
                    "管理者密碼",
                    type="password",
                    help="密碼只在伺服器端與環境設定值比較。",
                )
                login_submitted = st.form_submit_button(
                    "管理者登入",
                    use_container_width=True,
                )

            if login_submitted:
                if hmac.compare_digest(
                    admin_password_input,
                    configured_admin_password,
                ):
                    st.session_state.admin_authenticated = True
                    st.success("管理者登入成功。")
                    st.rerun()
                else:
                    st.error("密碼不正確。")
        else:
            header_col, logout_col = st.columns([5, 1])
            with header_col:
                st.success("管理者已登入")
            with logout_col:
                if st.button("登出", key="admin_logout"):
                    st.session_state.admin_authenticated = False
                    st.rerun()

            # 重新讀取檔案，避免沿用舊的記憶體資料。
            source_registry = SQLiteSourceRegistry(str(DATABASE_PATH))

            records = source_registry.list_records()
            pending_records = [r for r in records if r.get("status") == "pending"]
            approved_records = [r for r in records if r.get("status") == "approved"]
            suspended_records = [r for r in records if r.get("status") == "suspended"]
            rejected_records = [r for r in records if r.get("status") == "rejected"]

            count_cols = st.columns(4)
            count_cols[0].metric("待審核", len(pending_records))
            count_cols[1].metric("已核准", len(approved_records))
            count_cols[2].metric("已暫停", len(suspended_records))
            count_cols[3].metric("已拒絕", len(rejected_records))

            category_labels = {
                "official": "政府主管機關",
                "legal_primary": "原始法規／法律資料",
                "academic": "學術及專業研究",
                "quality_media": "公共及深度調查媒體",
                "general_media": "一般新聞媒體",
                "unknown": "未知來源",
            }
            category_options = list(category_labels.keys())

            st.markdown("### 待審核網站")
            if not pending_records:
                st.info("目前沒有待審核網站。搜尋時發現的新網域會自動出現在這裡。")

            for record in pending_records:
                domain = record["domain"]
                suggestion = record.get("ai_suggestion") or {}
                with st.container(border=True):
                    st.markdown(f"**{record.get('title') or domain}**")
                    st.write(f"網域：`{domain}`")
                    st.write(f"網址：{record.get('url', '')}")
                    st.caption(
                        "AI 建議分類："
                        + category_labels.get(suggestion.get("category"), "尚無建議")
                    )
                    if suggestion.get("reason"):
                        st.write(f"AI 建議理由：{suggestion['reason']}")
                    if suggestion.get("topics"):
                        st.write("相關議題：" + "、".join(suggestion["topics"]))

                    selected_category = st.selectbox(
                        "管理者正式分類",
                        options=category_options,
                        format_func=lambda value: category_labels[value],
                        index=(
                            category_options.index(suggestion["category"])
                            if suggestion.get("category") in category_options
                            else category_options.index("unknown")
                        ),
                        key=f"registry_category_{domain}",
                    )
                    review_reason = st.text_area(
                        "審核理由（必填）",
                        key=f"registry_reason_{domain}",
                        placeholder="例如：已檢查網站主辦單位、編輯政策及資料來源。",
                        height=80,
                    )
                    action = st.radio(
                        "審核決定",
                        ["核准", "拒絕"],
                        horizontal=True,
                        key=f"registry_action_{domain}",
                    )
                    if st.button(
                        "送出審核決定",
                        key=f"registry_submit_{domain}",
                        type="primary",
                    ):
                        if not review_reason.strip():
                            st.error("請填寫審核理由，才能留下管理紀錄。")
                        else:
                            try:
                                actor = get_admin_actor()
                                if action == "核准":
                                    source_registry.approve(
                                        domain,
                                        category=selected_category,
                                        actor=actor,
                                        reason=review_reason.strip(),
                                    )
                                    st.success(f"{domain} 已核准並分類。")
                                else:
                                    source_registry.reject(
                                        domain,
                                        actor=actor,
                                        reason=review_reason.strip(),
                                    )
                                    st.success(f"{domain} 已拒絕。")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"審核操作失敗：{type(exc).__name__}: {exc}")

            st.markdown("### 已核准網站")
            if not approved_records:
                st.info("目前沒有已核准的自訂網站。")
            for record in approved_records:
                domain = record["domain"]
                with st.container(border=True):
                    st.markdown(f"**{domain}**")
                    st.write(
                        "正式分類："
                        + category_labels.get(record.get("category"), str(record.get("category")))
                    )
                    st.caption(
                        f"審核者：{record.get('reviewed_by') or '未記錄'}｜"
                        f"審核時間：{record.get('updated_at') or '未記錄'}"
                    )
                    suspend_reason = st.text_input(
                        "暫停理由（必填）",
                        key=f"registry_suspend_reason_{domain}",
                    )
                    if st.button(
                        "暫停此來源",
                        key=f"registry_suspend_{domain}",
                    ):
                        if not suspend_reason.strip():
                            st.error("請填寫暫停理由。")
                        else:
                            try:
                                source_registry.suspend(
                                    domain,
                                    actor=get_admin_actor(),
                                    reason=suspend_reason.strip(),
                                )
                                st.success(f"{domain} 已暫停。")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"暫停操作失敗：{type(exc).__name__}: {exc}")

            with st.expander("查看其他狀態及完整審核紀錄"):
                other_records = suspended_records + rejected_records
                if other_records:
                    st.dataframe(
                        [
                            {
                                "網域": r.get("domain"),
                                "狀態": r.get("status"),
                                "分類": r.get("category"),
                                "審核者": r.get("reviewed_by"),
                                "理由": r.get("review_reason"),
                                "更新時間": r.get("updated_at"),
                            }
                            for r in other_records
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )
                audit_log = source_registry.get_audit_log()
                if audit_log:
                    st.markdown("#### 審核歷程")
                    st.dataframe(
                        [
                            {
                                "網域": item.get("domain"),
                                "動作": item.get("action"),
                                "管理者": item.get("actor"),
                                "理由": item.get("reason"),
                                "時間": item.get("timestamp"),
                            }
                            for item in reversed(audit_log)
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.caption("尚無審核紀錄。")


# ==========================================
# 8. 來源差異與衝突分析
# ==========================================

st.subheader("⚖️ 來源差異與衝突分析")

st.caption(
    "請將兩個來源的主張分別輸入，系統會比較主題、適用對象、"
    "條件及期間。這是初步規則比對，不會自動裁定哪個來源正確。"
)

available_sources = (
    st.session_state.search_result.get("sources", [])
    if st.session_state.search_result else []
)

default_a = available_sources[0] if len(available_sources) > 0 else {}
default_b = available_sources[1] if len(available_sources) > 1 else {}

with st.expander("輸入兩個來源的主張", expanded=False):
    st.caption(
        "若剛完成搜尋，可將來源清單中的網址及標題複製到下方。"
        "目前系統不會假裝已自動逐篇讀取及核實來源原文。"
    )

    with st.form("conflict_analysis_form"):
        col_a, col_b = st.columns(2)

        with col_a:
            st.markdown("#### 來源 A")
            title_a = st.text_input(
                "來源 A 標題",
                value=default_a.get("title", ""),
                key="conflict_title_a"
            )
            url_a = st.text_input(
                "來源 A 網址",
                value=default_a.get("url", ""),
                key="conflict_url_a"
            )
            claim_a_text = st.text_area(
                "來源 A 的主要主張",
                placeholder="請用一句話描述來源 A 的說法",
                key="conflict_claim_a",
                height=100
            )
            subject_a = st.text_input(
                "適用對象 A",
                placeholder="例如：非受僱者",
                key="conflict_subject_a"
            )
            condition_a = st.text_input(
                "適用條件 A",
                placeholder="例如：持居留證且符合居留期間條件",
                key="conflict_condition_a"
            )
            period_a = st.text_input(
                "適用期間 A",
                placeholder="例如：2026 年現行規定；不確定可留白",
                key="conflict_period_a"
            )
            polarity_a = st.selectbox(
                "主張方向 A",
                ["未標註", "positive", "negative"],
                key="conflict_polarity_a",
                help="只有能明確判斷肯定或否定時才選擇。"
            )

        with col_b:
            st.markdown("#### 來源 B")
            title_b = st.text_input(
                "來源 B 標題",
                value=default_b.get("title", ""),
                key="conflict_title_b"
            )
            url_b = st.text_input(
                "來源 B 網址",
                value=default_b.get("url", ""),
                key="conflict_url_b"
            )
            claim_b_text = st.text_area(
                "來源 B 的主要主張",
                placeholder="請用一句話描述來源 B 的說法",
                key="conflict_claim_b",
                height=100
            )
            subject_b = st.text_input(
                "適用對象 B",
                placeholder="例如：有一定雇主之受僱者",
                key="conflict_subject_b"
            )
            condition_b = st.text_input(
                "適用條件 B",
                placeholder="例如：受僱於符合規定的投保單位",
                key="conflict_condition_b"
            )
            period_b = st.text_input(
                "適用期間 B",
                placeholder="例如：2026 年現行規定；不確定可留白",
                key="conflict_period_b"
            )
            polarity_b = st.selectbox(
                "主張方向 B",
                ["未標註", "positive", "negative"],
                key="conflict_polarity_b",
                help="只有能明確判斷肯定或否定時才選擇。"
            )

        conflict_topic_input = st.text_input(
            "兩個主張共同討論的主題",
            placeholder="例如：全民健保投保資格",
            key="conflict_topic"
        )

        conflict_submitted = st.form_submit_button(
            "⚖️ 比較兩個來源的主張",
            use_container_width=True
        )

    if conflict_submitted:
        required_values = [
            title_a, url_a, claim_a_text,
            title_b, url_b, claim_b_text, conflict_topic_input
        ]

        if not all(value.strip() for value in required_values):
            st.warning("請填寫兩個來源的標題、網址、主張及共同主題。")
        else:
            source_a_meta = get_conflict_source_meta(url_a.strip())
            source_b_meta = get_conflict_source_meta(url_b.strip())

            claim_a = {
                "claim": claim_a_text.strip(),
                "source_title": title_a.strip(),
                "source_url": url_a.strip(),
                "source_category": source_a_meta["category"],
                "source_weight": source_a_meta.get("weight", 0),
                "source_weight_note": source_a_meta.get("weight_source", ""),
                "topic": conflict_topic_input.strip(),
                "subject": subject_a.strip(),
                "condition": condition_a.strip(),
                "valid_period": period_a.strip(),
                "polarity": None if polarity_a == "未標註" else polarity_a,
            }

            claim_b = {
                "claim": claim_b_text.strip(),
                "source_title": title_b.strip(),
                "source_url": url_b.strip(),
                "source_category": source_b_meta["category"],
                "source_weight": source_b_meta.get("weight", 0),
                "source_weight_note": source_b_meta.get("weight_source", ""),
                "topic": conflict_topic_input.strip(),
                "subject": subject_b.strip(),
                "condition": condition_b.strip(),
                "valid_period": period_b.strip(),
                "polarity": None if polarity_b == "未標註" else polarity_b,
            }

            st.session_state.conflict_result = compare_claims(
                claim_a, claim_b
            )

if st.session_state.conflict_result:
    conflict = st.session_state.conflict_result
    status = conflict.get("status")

    st.markdown("### 分析結果")

    if status == "contradiction":
        st.error("偵測到明確相反主張，但仍須人工核對原文。")
    elif status == "different_context":
        st.info("兩個來源的適用情境不同，不應直接視為矛盾。")
    elif status == "possible_conflict":
        st.warning("發現可能的資訊差異，建議人工核對。")
    elif status == "insufficient_information":
        st.warning("目前資訊不足，無法可靠比較。")
    else:
        st.success("目前未發現明確矛盾。")

    st.write(f"**判斷：** {conflict.get('label', status)}")
    st.write(f"**原因：** {conflict.get('reason', '')}")

    if conflict.get("sources"):
        st.markdown("#### 來源及權重")
        for source in conflict["sources"]:
            weight_text = (
                str(source.get("weight"))
                if source.get("weight") not in (None, 0)
                else "未取得動態權重"
            )
            st.markdown(
                f"- **{source.get('title')}**｜"
                f"{source.get('category')}｜"
                f"檢索優先級 {weight_text}｜"
                f"[查看來源]({source.get('url')})"
            )

    st.caption(
        conflict.get(
            "warning",
            "此結果僅為初步比對，不能取代原始資料查證及人工審核。"
        )
    )

st.divider()

st.subheader("💬 Agent 工作區")

st.caption(
    "提供影片主題與參考資料，"
    "由新厝邊協助規劃生活情境短劇。"
)

# ==========================================
# 9. 初始歡迎訊息
# ==========================================

if not st.session_state.messages:

    with st.chat_message("assistant", avatar="🏡"):

        st.markdown("""
### 歡迎使用新厝邊 AI！

我是協助新住民團體製作多語生活資訊影片的 AI 助手。

目前可以協助您：

- 規劃生活情境短劇主題
- 整理您提供的參考資料
- 草擬劇本與分鏡
- 產生中越雙語字幕初稿

請先在左側設定影片主題，或直接告訴我您的需求。

**資訊正確優於製作速度，所有內容皆須經人工確認。**
        """)

# ==========================================
# 10. 顯示歷史對話
# ==========================================

for message in st.session_state.messages:

    avatar = (
        "🏡" if message["role"] == "assistant"
        else "👤"
    )

    with st.chat_message(
        message["role"],
        avatar=avatar
    ):
        st.markdown(message["content"])

# ==========================================
# 11. 接收使用者輸入
# ==========================================

prompt = st.chat_input(
    "告訴新厝邊您想製作什麼影片..."
)

if prompt:

    user_message = {
        "role": "user",
        "content": prompt
    }

    with st.chat_message("user", avatar="👤"):
        st.markdown(prompt)

    # 整合專案設定
    project_context = f"""
    目前專案設定：

    影片主題：{topic or "尚未設定"}
    參考資料：{reference or "尚未提供"}
    預計長度：{duration}
    輸出語言：{language}

    系統目前的實際能力：

    1. 文字生成與雙語能力：
       支援主題規劃、劇本生成、繁體中文與越南語翻譯，
       並能延續目前對話中的上下文及任務設定。

    2. 官方資訊檢索與來源管理：
       已整合網路搜尋、主題分類、來源權重排序、
       來源登錄管理及資訊衝突檢查功能。

    3. 證據檢索與事實查核：
       支援官方網頁內容擷取、證據索引、
       事實主張與證據對應，以及人工審核流程。
       來源權重及證據對應不代表內容必然正確，
       仍須確認證據是否真正支持相關主張。

    4. 知識庫與記憶管理：
       已實作 SQLite 來源管理及長期角色記憶庫。
       支援角色設定、參考圖片、配音設定及跨影片角色重用。
       尚未建置完整的持久化向量 RAG 知識庫。
       雲端本機資料庫不保證永久保存。

    5. AI 影音生成：
       已整合 AI 圖片生成、角色參考圖片、
       分鏡生成、越南語文字轉語音（TTS）、
       中越雙語字幕及 FFmpeg MP4 影片合成。
       目前採用靜態分鏡圖片搭配語音及字幕，
       並非完整的動態 AI 動畫生成。

    6. 人工審核與安全規範：
       正式知識影片必須經過證據檢查及人工核准。
       不得自行發布影片，不得提供無依據的專業保證，
       不得使用未經同意的真人肖像或聲音。

    7. 工具使用與能力限制：
       影音生成須透過系統中的影片製作及視覺工作室操作。
       一般聊天回答不代表已實際執行影音生成工具。
       只有在工具成功執行並取得輸出檔案後，
       才能宣稱已生成圖片、音檔或影片。
       雲端功能是否正常須以實際執行結果為準。

    8. 尚待完善的功能：
       完整向量知識庫、匿名回饋分析、
       雲端資料永久保存及大規模使用者成效評估，
       仍屬後續開發與驗證項目。
    """

    # ======================================
    # 12. 呼叫 GPT API
    # ======================================

    with st.chat_message("assistant", avatar="🏡"):

        with st.spinner("新厝邊正在處理您的需求..."):

            try:

                response = client.responses.create(
                    model=MODEL,
                    instructions=(
                        soul + "\n\n" + project_context
                    ),
                    input=(
                        st.session_state.messages
                        + [user_message]
                    ),
                    max_output_tokens=2000
                )

                answer = response.output_text

                if not answer:
                    st.warning("模型未回傳文字，請重新嘗試。")

                else:

                    st.session_state.messages.append(
                        user_message
                    )

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer
                    })

                    st.session_state.api_calls += 1

                    if response.usage:

                        st.session_state.input_tokens += (
                            response.usage.input_tokens or 0
                        )

                        st.session_state.output_tokens += (
                            response.usage.output_tokens or 0
                        )

                    st.rerun()

            except Exception as e:

                st.error(
                    "API 請求失敗，請檢查網路、"
                    "API 權限及帳戶額度。"
                )

                # 詳細錯誤僅輸出至本機終端機
                print(
                    "OpenAI API Error:",
                    type(e).__name__
                )
