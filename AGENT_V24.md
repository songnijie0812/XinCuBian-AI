# V2.4｜YouTube API transport (離線驗證)

新增 agent_youtube.py，使用注入的 YouTube Data API v3 client；沒有內建 OAuth 登入、沒有登入密碼、沒有自動上傳排程。尚未連到真實頻道。

## 已實作
- 驗證 OAuth 取得的頻道識別與指定頻道一致。
- 私人影片上傳：影片 SHA-256、頻道、標題、說明、兒童向分類都列入核對清單；人工觀看影片並核准完全相符的雜湊才送出。狀態固定 private；既有不明上傳嘗試禁止自動重送。
- 自有頻道影片留言讀取：一次最多20筆、不取顯示名稱或作者連結、不自動保存留言內容。
- 單一人工確認的留言回覆：綁定指定影片、指定留言與確切文字；禁止未經同意的批次留言。未能確定送出結果，先人工核對再處理。
- 測試使用假 API，包含操作其他頻道阻擋、私人上傳、未授權阻擋及防重複。

## 待實作／驗收
1. 由頻道管理者以正式 OAuth 同意畫面明確授權；不提供 Google 密碼、驗證碼或任何 token 給聊天或 GitHub。依平台規定使用具資格且獲授權帳號。
2. 真實頻道測試，確認 Google API 權限、平台限制與適用政策；有 OAuth 需求時才另加 google-api-python-client/google-auth 依賴。
3. GPT 留言分類、回覆草案與主題建議；先用去識別化測試資料，真人資料處理需取得相應同意。高風險事實須先查證，不自動發送。
4. 人工最終發布、內容標示、平台權限與資料保留管控。此版沒有公開發布功能。

官方文件：
https://developers.google.com/youtube/data/reference/rest/v3/videos/insert
https://developers.google.com/youtube/data/guides/implementation/channels
https://developers.google.com/youtube/data/guides/implementation/comments
https://developers.google.com/youtube/terms/developer-policies

測試：python -m unittest test_agent_youtube -v
