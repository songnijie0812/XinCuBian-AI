# 新厝邊 AI Agent v3.0｜獨立營運中心

入口：`agent_dashboard.py`。既有 `app.py` 和網站部署設定不變。

## 啟動
在這個開發分支、已設定 Python 環境的專案目錄執行：
```bash
pip install -r requirements_agent.txt
python -m streamlit run agent_dashboard.py
```
只供本人控制的本機或私人開發工作區使用。此版本不是多人登入系統，不要將它部署為公開網站。資料是執行環境本機的檔案，不會自動同步本機與雲端。

## 五個工作區
1. 營運總覽：每週一部目標、本週主題備忘、正式任務／分鏡／完成紀錄數。週備忘不會自動觸發 Agent。
2. Agent 任務：一鍵執行零 API 固定模擬流程；可查看本機真實任務的決策事件、腳本與原文證據。模擬和正式紀錄分開。
3. 分鏡與查證：檢視分鏡內容、核對碼、片尾證據和審核結果；仍須另行人工核對並使用既有製作程序。
4. 歷史作品：在對應分鏡、核准紀錄、影片及品質報告雜湊相符的情況下，播放 MP4、查看品質提醒、儲存人工回饋。回饋不等於作品核准。
5. 角色與記憶：固定品牌參考圖、候選聲線、既有試聽素材（若存在）、核准聲線狀態與改善方向。

不啟用付費生成、排程、外部發布或留言功能。原本 CLI 的正式製作流程依然獨立。
紀錄列表最多顯示各類最近 100 筆；儲存的初篩結果不證明資料現行有效。

## 驗證
```bash
python -m unittest test_agent_dashboard test_agent_v21 test_agent_policy test_agent_production test_agent_cinema test_agent_reflection -v
```
本輪執行環境未安裝 Streamlit，已做語法與純 Python 資料層測試；尚未在實際 iPad 或 Streamlit 瀏覽器驗證新介面。
