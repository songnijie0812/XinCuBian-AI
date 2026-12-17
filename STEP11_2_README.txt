新厝邊 AI — STEP 11.2 管理介面 + SQLite 版

本套件以你上傳的 app.py 與 official_search.py 為基礎，新增管理者來源審核介面，
並把來源登錄與審核紀錄改存 SQLite，符合先前選定的展示資料庫。

套件內容：
- app_integrated_v04.py：整合管理者登入、待審核／核准／拒絕／暫停及審核紀錄的 Streamlit 主程式。
- sqlite_source_registry.py：SQLite 版來源登錄，保留 SourceRegistry 主要方法介面。
- search_integration.py：更新為預設使用 SQLiteSourceRegistry，並可注入測試 registry。
- source_manager_v04.py：STEP 10.5 來源分類、URL 正規化與去重。
- source_registry.py：原始來源登錄模組（保留作為資料驗證及相容基礎）。
- tools/official_search.py：你提供的 Search Tool v0.5。
- tests：SQLite registry、SQLite 搜尋整合及 STEP 11 搜尋整合測試。

安裝／替換：
1. 先備份目前的 app.py、search_integration.py、tools/official_search.py。
2. 將 app_integrated_v04.py 複製到專案根目錄，改名 app.py。
3. 將 sqlite_source_registry.py、search_integration.py、source_manager_v04.py、
   source_registry.py 放在專案根目錄。
4. 將 tools/official_search.py 放入原本的 tools 資料夾。
5. 保留原有 topic_config.py、weight_config.py、topic_classifier.py、
   source_evaluator.py、conflict_detector.py、soul.md、.env 及 requirements.txt。
6. 確認 tools 資料夾有 __init__.py（沒有才新增空檔）。

PowerShell 啟動：
$env:NEW_NEIGHBOR_ADMIN_PASSWORD="請自行設定一組強密碼"
$env:NEW_NEIGHBOR_ADMIN_NAME="管理者"
python -m streamlit run app.py

SQLite：
- 預設資料庫：data/new_neighbor.db
- 可用 NEW_NEIGHBOR_DB_PATH 指定持久化磁碟上的絕對路徑。
- app.py 與搜尋後端共用同一個 SQLite 檔案。
- SQLite 使用 WAL、busy timeout、參數化 SQL、交易及索引。
- 資料庫只儲存來源網域、分類、狀態及審核紀錄；不儲存使用者對話或個人資料。

管理者安全：
- 未設定 NEW_NEIGHBOR_ADMIN_PASSWORD 時，管理者功能不會啟用。
- 密碼不寫入程式碼；公開部署時請放在主機環境變數或 Secrets。
- 目前是單一管理者密碼的展示版，不是完整多帳號 RBAC。
- 公開部署時，NEW_NEIGHBOR_DB_PATH 必須指向持久化磁碟；若主機檔案系統是暫存的，
  重新部署或重啟可能遺失 SQLite 檔案。
- 請勿把 .env、資料庫檔案或管理者密碼提交到公開 Git repository。

測試：
在專案根目錄執行：
python test_sqlite_source_registry.py
python test_sqlite_search_integration.py
python test_search_integration.py

限制：
- 本環境已完成 Python 語法編譯及離線測試；沒有在此環境啟動 Streamlit 瀏覽器進行互動測試。
- 尚未執行真實 OpenAI API 端到端搜尋。
- 網域核准不代表每篇文章完成事實查證。
