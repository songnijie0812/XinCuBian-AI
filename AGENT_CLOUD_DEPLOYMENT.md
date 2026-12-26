# 每日雲端待審影片（GitHub Actions）

此配置是部署候選，不代表已啟用排程或完成線上驗收。仍保留 Codespaces 本機管理介面。

## 一次性設定

1. 正式運作的儲存庫必須為私人，公開儲存庫不得保存待審影片或任務快照。可選擇將既有庫私人化，或另建私人執行庫並保留公開程式碼庫。
2. 將已驗證的開發分支及 `.github/workflows/agent-daily.yml` 合併到執行庫預設分支，確保 Actions 已啟用。
3. 在執行庫 Settings → Secrets and variables → Actions → New repository secret，設定 `OPENAI_API_KEY` 為既有金鑰。不要將金鑰交給聊天、寫入 Git、輸出到日誌。
4. 在 Actions 選 XinCuBian daily agent → Run workflow。先保留 live=false，執行離線測試。確認成功後，於台灣時間 09:00 後選 live=true 手動測試一次；無需等待隔天。若尚未到 09:00，正式排程入口只做預檢。
5. 驗收私有待審影片後，在 Actions 的 Variables 新增 `XINCUBIAN_DAILY_ENABLED=true` 啟用每日排程。如果要停止，將變數改為 false 或移除；不需要修改程式。

每天 UTC 01:00（台灣 09:00）由 GitHub 執行，可有排隊延遲，並非保證精準到分鐘。雲端模式不要求 iPad 或 Codespaces 開機。第一次雲端執行建立獨立記憶，並使用先前已試聽確認的 Mai coral / Minh onyx 聲線雜湊紀錄；若角色設定改版則停止等待新確認。

## 下載與檢查

在私人儲存庫 Actions → 對應執行記錄 → Artifacts → xincubian-state。內含 data/（決策、查證、排程、記憶）和 outputs/（待審影片及製作收據）。兩者保留 30 天；定期備份，正式展示所需成果另外保存。下一次正式執行復原最近一次正式執行的快照，不允許另開本機同日排程，以免重複付費。私人紀錄仍可由具有該庫讀取權限的人存取，不應將金鑰寫入 data 或 outputs。現有 Codespaces 成果不會被自動搬走或刪除。

若上次工作未建立 artifact（例如中途取消或平台錯誤），下次正式執行會停止，避免失去記憶或無意重複付款。不要用 Actions 的 Re-run 按鈕重複正式付費執行；先核對上一次執行及復原快照，之後再使用新 workflow dispatch。每次排程只製作一項當日任務，初篩不通過便保留失敗紀錄，非保證每日一定有影片。

## 邊界

- 此工作流程不會發布、上傳 YouTube 或回覆留言。
- 不會將待審影片當作人工核准。正式串接須另做 OAuth、頻道核對、私人上傳及人工公開驗收。
- 不會使用 API 金鑰於離線測試。正式工作受既有分段 API 次數限制、60 分鐘 runner timeout、同時一個 workflow 與每日任務紀錄限制。
- GitHub Actions 主機和 API may have usage charges; 啟用前確認帳戶可用額度。
- 在私人 runner 以實際金鑰成功執行並再次驗證隔日觸發前，不宣稱雲端排程已部署成功。
