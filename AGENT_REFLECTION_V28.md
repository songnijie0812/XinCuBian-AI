# 新厝邊 AI v2.8：作品改善記憶、官方資料 QR 片尾卡

獨立 Agent 分支，原 Streamlit 入口不變。同一套腳本、證據、人工確認與角色聲線閘門仍適用。

## 作品改善記憶
- 每次正式 CLI render 完成後，保存品質報告中的固定分類至 data/agent_reflections/。
- 相同分鏡只計一次；重做影片後失效的人工作品回饋不會沿用。
- 人工看完影片後可執行離線回饋，例如：
  python agent_reflection.py outputs/agent_reviewed/實際資料夾 --feedback voice_mismatch subtitle_readability --confirmed
- 新一集企劃與分鏡規劃會使用最多五項常見改善方向。僅為創作提醒，不是法律證據、不訓練模型、不解除人工審核。
- 本地記憶不是跨機或多使用者雲端同步；請保留備份。

## 官方 QR 卡
- 安裝 Agent 額外依賴：pip install -r requirements_agent.txt。
- 正式 render 自動產出 source_card.png（720×1280）及 source_card.json，從核准證據索引內、受支持的主張選出至少一個符合 HTTPS .gov.tw 的連結。
- 卡片只代表其中一項官方參考資料；其他符合條件的網址留在 JSON 內。
- 沒有合格官方網址時不產生假 QR。QR 卡獨立輸出，尚未嵌入 MP4；不更動原30秒片長。
- 仍需人工實際掃描、核對來源現行有效性及影片內容。

## 離線驗證
python -m unittest test_agent_v21 test_agent_policy test_agent_production test_agent_cinema test_agent_reflection -v

測試使用合成素材與 FFmpeg，不使用付費 API，不代表正式影片已驗收。
