# 新厝邊 AI v2.5 — 營運規則與固定品牌角色

本版只在 `feature/autonomous-agent` 開發；不改動目前 Streamlit 網站。

- 營運目標：每七天一部 30 秒中越雙語生活資訊影片（Asia/Taipei）。
- `agent_policy.json` 記錄營運偏好；`weekly_due` 可判斷距上次成功私人上傳是否已滿七天。這是排程判斷工具，尚未接上排程器；手動測試不受週期限制。
- 品牌角色暫定「小厝 / Cáo Nhỏ」：原創圓潤橘色小狐狸，薄荷綠領巾，固定 coral 聲線。配角可因劇情變化。品牌名稱及造型仍待管理者確認。
- Agent 自行選題、檢索、撰稿、查證；既有腳本人工審核不可被跳過。分鏡生成須包含品牌角色，且同一品牌聲線固定。影片與核准分鏡的摘要綁定參考圖，重做時沿用同一原始 PNG，不再逐集重生參考圖。AI 場景生成仍可能有外觀偏差，正式發布前須看片。
- 正式影片目標為私人上傳；公開發布只由人於 YouTube Studio 核准操作。尚未接通真實 YouTube OAuth 或週期排程。現有 v2.4 每次上傳與留言的明確確認仍保留，不因營運設定而自動取得外部帳戶權限。
- 既有證據查證不會被新設定略過；沒有足夠原文就停止。

## 確認品牌參考圖（未完成）

先人工檢視原創角色 PNG 是否符合角色規格。準備好才執行：

```bash
python agent_brand.py approved-brand.png --confirm-original
```

PNG 需為 128–4096 像素、最大 20 MB。資料寫入本地 `data/agent_brand/`，不能無聲覆蓋既有角色；備份該資料夾才能跨裝置使用。不可提交私人資料或 API 金鑰。參考圖必須核准登錄，先前無品牌綁定的分鏡須重新規劃、查證及確認後才可生成。這個命令不呼叫 API。

## 離線檢查

```bash
python agent_policy.py
python -m unittest -v test_agent_policy test_agent_v21 test_agent_production test_agent_youtube
```

測試使用模擬 API、合成素材，不操作真實頻道，不消耗 OpenAI 額度。
