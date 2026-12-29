# 新厝邊 AI — 多 Agent 架構

單一 Agent 擴充為 **1 個主編（Orchestrator）＋ 5 個專門 Agent**。
每個 Agent 有自己的角色規格（soul）、輸入輸出、可用工具與升級規則；
Agent 之間不直接互呼叫，全部經主編以 `HandoffMessage` 路由，
因此每一步都可稽核、可重播。程式在 `agents/`，測試在 `test_agents.py`。

## 架構圖

```mermaid
flowchart LR
    T[觸發層<br/>每日 08:00 排程 / 手動] --> O[Orchestrator<br/>主編 Agent]
    O --> S[Scout<br/>趨勢選題]
    S --> V[Verifier<br/>查證]
    V --> C[Creator<br/>創作]
    C --> R[Reviewer<br/>審核]
    R -- 退回（最多 2 次） --> C
    R -- 通過 --> H{{人工審核閘門<br/>管理者確認}}
    H -- human_confirmed --> P[Publisher<br/>發布]
    P --> IG[(Meta Graph API<br/>@xincubian.ai)]
    S -. needs_human .-> H
    V -. 查無官方來源 / 矛盾 .-> H
    R -. 退回超限 .-> H
```

```text
觸發 ─▶ 主編 ─▶ 選題 ─▶ 查證 ─▶ 創作 ─▶ 審核 ─▶ 人工確認 ─▶ 發布 ─▶ IG
                              ▲          │退回≤2次        │
                              └──────────┘        未確認一律不發（fail-closed）
```

## Agent 註冊表

| Agent | 使命 | 輸入 | 輸出 | 可用工具 | 升級人類條件 |
|---|---|---|---|---|---|
| Orchestrator 主編 | 排程、路由、最終交付，守人工閘門 | 觸發、候選題、人類決策 | 交付包、發布請求 | agent registry、cron/Actions | 任一 agent needs_human、退回超限、發布前 |
| Scout 趨勢選題 | 初篩值得做且做得對的題目 | 候選題＋四項評分 | 排序與選定題目 | 趨勢搜尋（注入）、topic_classifier | 總分 <12 或風險分 ≤2 |
| Verifier 查證 | 正確優於速度，不捏造不選邊 | 選定題目、主張與來源 | 已查證主張、衝突報告 | evidence_engine、conflict_detector、source_manager | 政策/權益/醫療/居留無官方來源、主張矛盾 |
| Creator 創作 | 中越雙語短劇，結尾吉祥物提問 | 題目、已查證主張、退回意見 | storyboard.json | LLM（注入）、character_memory、media_engine | 吉祥物走樣重生成兩次仍失敗 |
| Reviewer 審核 | 守正確、文化尊重與品牌規範 | storyboard、已查證主張 | 通過/退回＋checklist | soul.md checklist | 退回 2 次仍不合格、文化敏感判斷 |
| Publisher 發布 | 只在人類核准後經官方 API 發布 | 影片、caption、human_confirmed | media_id 或拒絕 | instagram_publisher | 未核准、憑證缺失、API 錯誤（不重試） |

每個 Agent 的規格同時以程式常數保存（`agents/*.py` 的 `SPEC`），
文件與程式一致，測試會驗證每個 Agent 都有 mission 與 escalation。

## Handoff 協定

所有交接都是同一種訊息（`agents/base.py: HandoffMessage`）：

```json
{
  "from_agent": "verifier",
  "to_agent": "creator",
  "task_id": "a1b2c3d4e5f6",
  "status": "ok | rejected | needs_human | error",
  "payload": { "selected": {}, "verified_claims": [] },
  "notes": "人類可讀的說明"
}
```

規則：`task_id` 全程不變，方便追蹤一支影片的完整決策鏈；
token 永遠不進 payload（只從 GitHub Secrets / 環境變數讀）。

## 選題評分（Scout rubric）

需求 demand、有趣 fun、可驗證 verifiable、風險 risk（5＝最安全），
各 1–5 分，總分 20。實測（2026-12-29）：「被問你是哪裡人」20 分入選並已發布。

## 迴圈與升級規則

- Reviewer 退回 Creator **最多 2 次**；第 3 次退回由主編升級人類，
  避免無限迴圈（`orchestrator.MAX_REVIEW_LOOPS = 2`，有測試覆蓋）。
- Verifier 對敏感類別（policy/rights/medical/residency/legal）
  無官方來源直接 `needs_human`，不進創作（fail-closed）。
- Publisher 只接受 `human_confirmed is True`，其他一律拒絕；
  payload 夾帶 token 直接 error。
- Creator 的劇本生成需要外部 LLM，以注入方式提供；
  未注入時誠實回 `needs_human`，不假裝生成（stub 有明確標記）。
  storyboard schema 驗證（雙語台詞、吉祥物結尾、caption）是真實程式。

## 共享狀態

| 狀態 | 形式 | 誰寫 | 誰讀 |
|---|---|---|---|
| storyboard.json | JSON（scenes/caption） | Creator | Reviewer、media_engine |
| 角色記憶 | SQLite（character_memory） | Creator | Creator（吉祥物一致性） |
| 來源登錄 | SQLite（source_registry） | Verifier | Verifier |
| 憑證 | GitHub Secrets environment | 管理者 | Publisher（執行時） |

## 對應課程判準

| 判準 | 本架構如何滿足 |
|---|---|
| 真正的 Agent（自主決策＋行動） | 主編自主路由五個專門 Agent 完成選題→查證→創作→審核，發布前才需人類簽名 |
| Soul | 全域 `soul.md` ＋ 每個 Agent 自己的 `SPEC`（使命/工具/升級規則） |
| Skills | 每個 Agent 對應既有模組（evidence/conflict/media/publisher 等），輸入輸出固定 |
| 架設於 LLM | LLM 負責判斷（選題、劇本）；規則引擎負責保證（閘門、schema、衝突偵測） |
| 跨系統 | Meta Graph API、GitHub Actions、ffmpeg、SQLite、影片模型 |
| 不依賴網站 | 每日 08:00 排程觸發；發布經 GitHub Actions workflow，實測 37 秒 PUBLISHED |
| 實際成果 | 第一支 Reel 已發布；4 個 PR、離線測試覆蓋交接協定與閘門 |
