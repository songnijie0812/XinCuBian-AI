# 新厝邊 AI Agent v2.1（自主決策核心）

本分支保留 main 的 Streamlit 系統；新增獨立 CLI，不依賴網頁。這是自主內容規劃階段，而非完整 YouTube 頻道營運 Agent。

## 入口

在專案根目錄執行（Python 3.10+）：

- `python agent_cli.py --demo`：固定測試案例，零 API、零網路；展示證據不足、換題、腳本修正與阻擋。不代表 GPT 真實決策。
- `python -m unittest test_agent_v21 -v`：離線回歸測試，包含現有證據閘門的合成資料測試。
- 安裝原本的依賴 `python -m pip install -r requirements.txt`，在環境變數或未追蹤的 .env 安全設定 OPENAI_API_KEY 後，以 `python agent_cli.py --live` 啟動真正 GPT 決策。此指令會呼叫付費 API；不要將 API key 寫入程式或 commit。
- 可以加 `--max-calls 8 --max-steps 6` 限制單次執行，但低上限可能在審核完成前停止。預設最多 18 次 Responses API 請求、12 次決策、3 次搜尋、3 次草稿；不是精準金額上限。無自動排程、無 SDK 自動重試。

## 設計

- Soul：沿用 soul.md 的使命與安全原則；本次授權自主選題，不代表核准發布。
- Skills：模型根據實際狀態選擇 select_topic、search、draft、screen 或 defer，宿主驗證可用技能和參數。
- 查證：沿用 official_search、SQLite registry、evidence_engine、video_gate。只接受核准且可擷取原文的臺灣政府網域。無證據不能起草；重新搜尋、換題或修改腳本會清空舊審核。模型不能宣告已通過。
- Replanning：搜尋無來源或初篩失敗時，下一輪選擇換題、改查詢、重寫或暫停；API 例外則安全停止。
- Memory：data/agent_runs 下保存本次操作摘要、來源、草稿及初篩報告；下一次以最近待審核主題避免完全重複。既有來源審核資料庫沿用。資料目錄本機保存、不提交 Git。
- 最終狀態 awaiting_human_review 僅指既有證據初篩通過，絕非官方認證或人工核准；日期未知、語言與風險仍由人核對。程式沒有公開發布或留言工具。

## 後續

下一階段：可驗收的雙語分鏡與影音工具（保留人工審核）；再接授權的 YouTube 測試介面及留言草稿；最後加入授權管控、反思、排程與費用管理。

限制：沒有實際 API key 時只能離線測試；既有 HTML 擷取不支援 PDF、JavaScript 頁面；既有 AI 主張篩檢並不等同獨立事實查證。首次雲端執行須另行驗證真實搜尋及模型輸出。
