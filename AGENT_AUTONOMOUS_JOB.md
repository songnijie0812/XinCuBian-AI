# 新厝邊：獨立自主影音 Agent

`agent_job.py` 是不依賴網頁的任務入口。Soul、宣告式技能清單、LLM 決策、工具、記憶及原本的人工審核閘門均保留。不是每一個動作都由模型決定：宿主強制權限、額度、階段順序與停止條件。

## 統一驗收入口（預設離線）
```bash
python agent_check.py
python agent_check.py inspect <任務ID>
```
檢查本機依賴、金鑰是否已設定（不讀出金鑰到畫面）、FFmpeg、雙語字型、最近更新的任務、原始與最終主張及查證錯誤。預設不呼叫 API、不修改任務。多個任務並存時可指定 ID，修正額度耗盡時不自動開新任務。
正式操作可用 `python agent_check.py start --live` 或 `python agent_check.py resume <任務ID> --live`；轉交原本 Agent CLI，並遵守原有權限與審核條件。

## 使用方式
使用現有 Python 環境與既有安全 API 設定。先完成一次品牌角色聲線試聽確認（沿用既有功能）。

```bash
python agent_job.py start --live --goal "為在臺灣生活的越南新住民製作一部簡單、具官方來源的30秒雙語生活情境短劇"
```
Agent 由目標自行選題、搜尋、草擬、查證，成功後立即規劃及重新查證分鏡，直到需要人工核對。在缺少品牌聲線核准時暫停。

```bash
python agent_job.py status <任務ID>
python agent_job.py resume <任務ID> --live
```
上述指令在前置條件補齊後繼續；已保存的腳本不會重生。若正式分鏡初篩未通過，正式模式會根據原腳本、原文與審核錯誤自主修正並獨立重新查證，整個任務最多修正兩次（每次最多兩次 GPT 請求）。舊分鏡與審核保留；耗盡預算或仍未通過時停止，不會自動核准。舊版已保存的 blocked 任務亦可 resume。

人工閱讀 `data/agent_storyboards/<核對碼>.json` 中的完整分鏡、原文、審核及聲線，確認事實、翻譯與風險後：
```bash
python agent_job.py resume <任務ID> --live --approve <核對碼> --facts --language --risk
```
生成本機 MP4 並記錄品質；仍須最終看片。若素材已齊備，可將 --live 改為 --offline 進行零 API 重編碼。

## 作業證據
- `soul.md`：身分與行為限制
- `skills/agent_skills.json`：實際讀取的技能清單
- `agent_core.py`：模型決策及技能派發
- `data/agent_jobs/`：目標、階段、時間、已保存的任務與分鏡識別碼
- `data/agent_runs/`：LLM 決策事件與證據
- `outputs/agent_reviewed/`：影片、聲音、片尾、品質暨雜湊紀錄

只在已完成階段成功保存後才可恢復；若程序在資料寫入與 checkpoint 之間被強制終止，可能需要重新執行該階段。無排程、無外部發布。付費 API 次數為分段上限，非金額。模型未通過初篩則不進入後續製作。

## 測試
`python -m unittest test_agent_job test_agent_dashboard_embedding test_agent_dashboard_actions test_agent_dashboard test_agent_v21 test_agent_policy test_agent_production test_agent_cinema test_agent_reflection -v`

本次測試使用模擬的查證／媒體資料；包含實際 FFmpeg 編碼測試。正式 API 執行需在有既有金鑰和套件的環境驗收。

## 自主待審影片模式（本機）

`python agent_check.py produce --live`：續作最近任務；若無任務便自動選題開始。初篩及分鏡查證通過後自動生成圖片、固定品牌配音、雙語字幕與待審 MP4。已完成稿件可重用；不會將草稿記為人工核准。

`python agent_check.py produce --live --new`：明確開始新影片，不重用最近任務。

`python agent_check.py review`：離線顯示分鏡、中越對白、畫面、查證原文及待審影片路徑。

`python agent_check.py weekly --live`：依 Asia/Taipei ISO 週建立或續作一項任務，同週完成後不重複製作。舊版每週手動入口保留相容性；正式每日排程請改用下方 agent_scheduler.py，兩者不要同時排程。須由可持續運作且保存 data/、outputs/ 及安全環境變數的排程主機觸發；本指令本身不啟動背景排程。Codespaces 休眠時不會自動執行。

草稿存放於 outputs/agent_drafts/<完整分鏡雜湊>/，全片及片尾標記「待審草稿・勿發布」，receipt 的 human_confirmed 為 false、ready_for_upload 為 false。正式審核、公開及外部平台操作與此流程分離；不自動宣稱查證正確。若初篩未通過、來源資格變更或固定角色設定缺失，仍停止並回報，而不是捏造核准。

## 每日排程與跨任務記憶

- 排程入口：`python agent_scheduler.py`（預覽，不使用 API）。
- 在有持久磁碟、已安裝依賴、已確認固定聲線及安全設定金鑰的 Linux 主機，可每小時呼叫 `python agent_scheduler.py --live --not-before 2026-12-26`。
- 排程時間預設為台灣時間每日 09:00；之後若主機恢復運作，可在同一天補跑，不補跑過去日期。每日保留同一任務 ID，最多兩次排程嘗試；已完成、被查證阻擋或待聲線確認的任務不會重複執行。重試不等於解除查證或人工審核。
- 排程僅生成本機待審 MP4。排程紀錄、分鏡及輸出都需要持久儲存。Codespaces 休眠時不會提供常駐排程；正式主機仍需另行安裝 cron 或其他等效排程器。
- 例如在持久 Linux 主機的 cron 每小時執行（將路徑替換成實際 Python 環境與專案位置，金鑰留在主機安全設定，不應寫入排程指令）：

  ```cron
  0 * * * * cd /path/to/XinCuBian-AI && /path/to/python agent_scheduler.py --live --not-before 2026-12-26 >> data/agent_scheduler.log 2>&1
  ```
- 已完成的初篩腳本主題提供給下一次 LLM 選題；對文字正規化後的同題名做硬性排除。不同寫法的語意近似主題仍由模型判斷。
- 待審影片的品質報告會在下次規劃時驗證影片與報告雜湊，僅累積固定技術品質代碼到 `data/agent_reflections/drafts/`；不得視為事實證據或人工批准。正式核准的記憶保持原有流程。
- 離線驗證：`python -m unittest test_agent_scheduler test_agent_v21 test_agent_reflection`。測試不消耗付費 API。

## 影音與管理介面更新

- 新任務的台詞／故事目標以初篩事實主張數自動選擇 45 或 60 秒；保留舊 30 秒分鏡的讀取與重編碼相容性。實際時間依語音延長，不強行剪除內容；超過 180 秒不標記完成。
- 自主任務預設高畫質 1080×1920（仍是基於已生成圖像的合成，不保證原始素材有原生 1080p 細節）；原已完成草稿保持不變，避免重複付費。
- 管理者解鎖後在「Agent 任務」可一鍵生成／續作待審影片；「待審影片」檢查分鏡、影音、品質報告完整性並播放，展示證據。不會變成人工核准或外部發布。
- 每日排程仍需常駐主機；管理介面不啟動背景排程。

## 2026-12-26 影片品質及排程驗收

- 新分鏡在影音 API 前拒絕角色標籤、同幕角色對話標記、中文混入越南語、欠缺中文的譯文及過長字幕。首次分鏡有一次格式重試；修正版仍須通過相同檢查及獨立證據初篩。這些機械式檢查不證明翻譯正確，不能取代人工審核。
- 圖像提示明確禁止 AI 繪製官方標誌、電話、網址、QR Code 及證件文字；仍須檢查成圖是否遵循指示。既有已完成影片及分鏡不改寫。
- 今日排程驗收：`python agent_scheduler.py --status`，只讀取本機每日排程紀錄、任務階段，並在存在待審影片時核對檔案雜湊。沒有紀錄不代表排程成功，不呼叫任何 API。
- 此版本尚未配置獨立常駐主機；只有排程程式並不等於每日自動執行。

### 期末展示的可重現順序

1. 說明 Soul（使命及限制）、Skills（搜尋及查證等細分能力）、Tools（實際 API／程式工具）、Memory（任務與品質紀錄）。
2. 在 Agent 工作台發出一次生成任務，讓 LLM 自己規劃選題、搜尋、調整腳本並觸發本機待審影音製作。
3. 顯示已保存的決策與來源證據、失敗重試、分鏡及影片，區分模型初篩與人工核准。
4. 顯示排程紀錄及跨任務記憶；未實際部署的能力列為待驗收，不當作已完成成果。

