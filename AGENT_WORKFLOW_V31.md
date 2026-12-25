# 新厝邊 AI Agent v3.1｜正式操作工作流

保留 v3.0 的離線預設與獨立入口 `agent_dashboard.py`。原 `app.py` 不變。

## 正式操作（私人執行環境）
新營運中心在預設狀態下不允許付費請求。若管理者已有專案的 API 設定，需在私人執行環境保留安全的環境變數或 Streamlit Secrets：
- OPENAI_API_KEY：既有 API 金鑰
- NEW_NEIGHBOR_ADMIN_PASSWORD：既有管理者密碼
- NEW_NEIGHBOR_ENABLE_LIVE_DASHBOARD：設為字串 "1" 才啟用正式操作
不得將金鑰或密碼提交至 GitHub。這是私人、單一操作者的開發工作台；不是公開多人服務。

## 介面流程
1. 管理者解鎖後，Agent 任務中明確同意費用，啟動正式自主選題／搜尋／腳本／初篩。最多 18 次 GPT 請求、12 步。
2. 角色與記憶：可生成缺少的 Mai、Minh 試聽音檔（最多 2 次），實際試聽後自行確認聲線。
3. Agent 任務：閱讀正式腳本及初篩資料，按「規劃分鏡」，最多 2 次 GPT 呼叫。後端仍檢查來源資格及角色核准。
4. 分鏡與查證：核對官方證據、越南語、風險三項，人工作出本次製作確認，再生成 MP4（最多 13 次圖片及語音請求）。不把初篩當人工審核。
5. 歷史作品：觀看影片、檢查警告、保存改善回饋。離線重編碼只使用現有素材，不消耗 API。

這些上限為呼叫次數，不是精確金額。外部模型費用、網路及帳戶額度依實際執行環境。作業鎖防止同一私人工作台同時執行多個操作，異常中斷時須確認工作確實停止後才清除鎖檔。

不啟動排程或公開發布。所有聲線、事實及成片仍需人工核對。

## 驗證
```
python -m unittest test_agent_dashboard_actions test_agent_dashboard test_agent_v21 test_agent_policy test_agent_production test_agent_cinema test_agent_reflection -v
```
本輪測試環境沒有 OpenAI 金鑰、SDK 或 Streamlit，因此正式 API 使用及網頁互動尚未實際驗收；測試代替真實付費流程的地方均使用模擬客戶端，FFmpeg 編碼測試仍實際執行。
