新厝邊 AI — STEP 11 整合第一批檔案

檔案：
1. source_manager_v04.py
   - 以你提供的 source_manager(2).py 為基礎，保留 STEP 10.5 網域分類、排序及 URL 去重。
2. search_integration.py
   - 串接 topic_classifier、weight_config、source_evaluator、source_registry。
   - 多議題分數分開保存；整體排序取各議題最高先驗，再以主要議題分數作同分排序。
   - 未有評估證據時，四項品質評分維持 incomplete，不虛構分數。
   - 新網域登錄 pending；管理者核准後，正式分類才會套用。
3. official_search_v05.py
   - 保留 search_official(client, query, model) 主要呼叫方式。
   - 先分類、再產生搜尋提示、執行 Web Search、整合來源。
4. test_search_integration.py
   - 三項整合離線測試。

安裝方式：
A. 將 source_manager_v04.py、search_integration.py 放在專案根目錄。
B. 將 official_search_v05.py 複製到 tools 資料夾，改名為 official_search.py，
   覆蓋舊檔前請先備份舊版。
C. 將 test_search_integration.py 放在專案根目錄。
D. 確認原本的 topic_config.py、weight_config.py、topic_classifier.py、
   source_evaluator.py、source_registry.py 均在專案根目錄。
E. 在專案根目錄執行：
   python test_search_integration.py

重要：
- 本批只完成搜尋後端整合，不代表 Streamlit 管理者 UI 已完成。
- app.py 暫時不需要改動，因為它原本呼叫 tools.official_search.search_official，
  新版保留該函式介面。
- 第一次搜尋未知網域時，會在專案根目錄建立 data/source_registry.json。
- 雲端部署時，這個 JSON 檔案所在磁碟必須具備持久化能力；後續 SQLite 階段再遷移。
- 分類及來源排序不是逐條事實查證。四項文章品質分數未取得證據時不會產生總分。
- 此版本尚未做真實 OpenAI API 端到端測試；需在使用者自己的 API 環境執行。
