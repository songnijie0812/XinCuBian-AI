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

`python agent_check.py weekly --live`：依 Asia/Taipei ISO 週建立或續作一項任務，同週完成後不重複製作。須由可持續運作且保存 data/、outputs/ 及安全環境變數的排程主機觸發；本指令本身不啟動背景排程。Codespaces 休眠時不會自動執行。

草稿存放於 outputs/agent_drafts/<完整分鏡雜湊>/，全片及片尾標記「待審草稿・勿發布」，receipt 的 human_confirmed 為 false、ready_for_upload 為 false。正式審核、公開及外部平台操作與此流程分離；不自動宣稱查證正確。若初篩未通過、來源資格變更或固定角色設定缺失，仍停止並回報，而不是捏造核准。
