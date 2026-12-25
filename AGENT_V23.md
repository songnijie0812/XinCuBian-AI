# V2.3｜自主影音製作

在 V2.1 的 GPT 自主選題與查證之後新增獨立影音入口。正式分鏡和最終影片必須由人審查；沒有自動上傳或公開發布。

## 流程

1. `python agent_cli.py --live` 取得真實 Agent 任務紀錄（需安全設定 OpenAI API key，可能計費）。新版紀錄保存原始證據及草稿 SHA-256，舊版資料須重新查證。
2. `python agent_production.py prepare data/agent_runs/任務ID.json --live`
   - 只處理通過原本證據初篩且來源資格仍符合的任務。
   - GPT 依既有腳本自主選角色外觀、分鏡和聲線；對實際分鏡重新查證，不能沿用先前的腳本核准。
   - 最多 2 次 Responses API 呼叫。輸出位於 data/agent_storyboards/；若 blocked，停止並需修正／重新查證。
3. 人工查看分鏡 JSON 中的原稿、每幕越南語／繁中字幕、聲線、官方原文、審核與風險警告，確認事實及翻譯適用。
4. `python agent_production.py render data/agent_storyboards/核對碼.json --approve 核對碼 --live`
   - 僅對明確批准且內容未變更的分鏡生成。若改過腳本、分鏡、證據或報告需重新審核。
   - 自動產生角色參考圖、每幕場景、越南語語音、雙語字幕及 MP4。
   - 每次最多 13 次圖片／語音請求；已存在且可讀的素材不重新計費（無法保證服務端失敗請求不收費）。先檢查字型與 FFmpeg。
   - 產出 outputs/agent_reviewed/，render_receipt.json 記錄 MP4 雜湊及最終看片待審核狀態。實際語音可能令 30 秒影片變長。
5. 人工觀看成品、核對畫面和音色、字幕與來源。完成前不宜對外發布。

SHA-256 是本機版本綁定機制，不是跨使用者的身份認證或數位簽章。仍需信任有本機檔案寫入權限的操作人。語音及實際圖片品質尚需母語者與人類檢查。

## 測試

`python -m unittest test_agent_v21 test_agent_production -v`

真實 FFmpeg 測試以程式生成的純色圖片與靜音 WAV 模擬付費素材；不呼叫 OpenAI，不是正式成片。測試環境需有系統 FFmpeg、Pillow 及中文字型與越南文字型。實際執行沿用 requirements.txt 與原有 media_engine、visual_studio。API 鑰匙一律不寫入 Git。

注意：這一版仍未驗收真正的 GPT／圖片／語音 API、YouTube OAuth；不設自動排程、不自動發布。
