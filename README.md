# 🏡 新厝邊 AI｜XinCuBian AI

**讓生活資訊跨越語言的距離。**  
將可靠的生活資訊整理成容易理解的多語言內容，協助新住民與在地居民更容易取得資訊。

> XinCuBian（新厝邊）以「厝邊」的鄰里意象為核心，致力於降低多語言生活資訊的理解與傳播門檻。

## 專案簡介

新厝邊 AI 是以 Streamlit 建置的 AI Agent 原型，結合資料搜尋、來源分類、證據檢視、腳本規劃與角色記憶等功能，協助使用者把生活議題轉化為多語言短影音企劃。

系統以繁體中文及越南語為主要語言情境，並將**資訊正確性、來源可追溯性與人工決策**放在創作流程的重要位置。

## 主要功能

- **AI 對話工作台**：以 Agent Soul 設定系統角色、服務對象及工作原則。
- **官方資訊搜尋與來源整理**：搜尋結果可進行來源分類、去重與議題相關性排序。
- **證據與風險檢視**：整理主張、來源及待確認事項；來源排序不等於事實已獲證實。
- **多語言影片企劃**：依主題、觀眾、語言、片長及風格產生腳本與分鏡初稿。
- **角色與分鏡工作室**：建立角色設定、生成分鏡及參考圖片。
- **長期角色記憶**：以本機 SQLite 保存虛構角色組合、外觀描述、說話者設定及使用紀錄。
- **人工審核流程**：正式資訊內容須檢查證據、語言與風險；AI 不會代替管理者核准或發布。
- **Instagram Reels 發布（選用）**：人工確認後，可在 Streamlit 直接上傳 MP4（Meta resumable upload），或透過 GitHub Actions 以公開影片 URL 手動發布至 `@xincubian.ai`；設定方式見 [Instagram 設定文件](docs/INSTAGRAM_SETUP.md)。影片合成含 Ken Burns 動態、固定字幕、音量正規化，及選用背景音樂（`assets/bgm.mp3` 或 `NEW_NEIGHBOR_BGM`，請只放有權使用的音樂）。

## 工作流程

1. 輸入生活議題及目標觀眾。
2. 搜尋並整理可用來源。
3. 檢視來源資格、原文證據及事實主張。
4. 產生影片企劃、腳本、分鏡與字幕初稿。
5. 人工確認內容及風險提醒。
6. 進入角色、圖片及後續影音製作流程。
7. 選用：影片完成並再次人工確認後，在 Streamlit 直接上傳發布 Instagram Reel，或透過 GitHub Actions 發布。

**重要：** 搜尋排名、網域分類或 AI 產生的摘要都不代表每項主張已完成查證。涉及法律、醫療、居留、薪資或公共服務的資訊，應核對主管機關原文及適用對象，並由適當人員審核。

## 技術架構

- Python
- Streamlit
- OpenAI API
- SQLite
- Pillow
- imageio-ffmpeg

### 主要檔案

| 檔案 | 用途 |
|---|---|
| `app.py` | Streamlit 主程式與工作台 |
| `soul.md` | Agent 身分、使命、創作規範及決策原則 |
| `search_integration.py` | 搜尋結果整合、來源分類及議題排序 |
| `source_manager.py` | 網址正規化、來源分類、去重及排序 |
| `source_registry.py`、`sqlite_source_registry.py` | 來源登錄及 SQLite 儲存 |
| `evidence_engine.py`、`video_gate.py` | 原文證據整理與製作前檢查 |
| `claim_review.py`、`conflict_detector.py` | 主張分類及差異檢視 |
| `video_studio.py` | 影片企劃、腳本、分鏡及人工確認介面 |
| `visual_studio.py` | 角色、分鏡圖片及角色記憶介面 |
| `character_memory.py` | 角色記憶庫 |
| `media_engine.py` | 影音處理相關模組 |
| `instagram_publisher.py` | 官方 Instagram API Reels 發布模組與 CLI |
| `.github/workflows/publish-instagram-reel.yml` | 手動檢查帳號或發布已人工確認 Reel 的 workflow |

## 本機安裝

建議使用 Python 虛擬環境。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements_media.txt
```

建立專案根目錄的 `.env` 檔案：

```dotenv
OPENAI_API_KEY=請填入自己的_API_Key
NEW_NEIGHBOR_ADMIN_PASSWORD=請設定管理者密碼
```

請勿將真實 API Key、密碼或含個人資料的資料庫提交到 GitHub。

啟動：

```powershell
streamlit run app.py
```

瀏覽器開啟 Streamlit 顯示的本機網址（通常為 `http://localhost:8501`）。

## 設定與資料保存

- Streamlit 外觀設定位於 `.streamlit/config.toml`。
- API Key 由環境變數 `OPENAI_API_KEY` 讀取。
- 管理者密碼可由 `NEW_NEIGHBOR_ADMIN_PASSWORD` 設定。
- 來源登錄及角色記憶使用 SQLite；預設資料位於本機 `data/`。
- 生成圖片、影片、音訊及其他工作成果應保存於本機輸出資料夾，不應直接提交至 Git。

雲端部署前，必須另外設定 Secrets、檢查檔案儲存及 SQLite 持久化策略。一般雲端執行環境的本機檔案可能在重新部署或重啟後消失；不要假設角色記憶會自動跨雲端工作階段保存。

## 專案狀態與限制

本 Repository 是持續開發中的專題原型。各模組的完成程度可能不同；請以實際執行及測試結果為準。

- 搜尋及來源分類不等同法律或事實認證。
- 正式腳本仍須人工確認適用對象、來源原文、日期、翻譯及風險。
- 角色記憶目前以本機 SQLite 為基礎；雲端持久化尚需額外設計及驗收。
- 圖片生成、語音、影片合成及 MP4 匯出應逐項測試；本 README 不宣稱所有部署環境均已完成端到端驗收。
- Instagram 發布模組已完成離線測試，但尚未以真實憑證進行 live 發布驗證；正式使用前須依 [Instagram 設定文件](docs/INSTAGRAM_SETUP.md) 完成 Meta App、GitHub Secrets 與 check mode。
- 使用 OpenAI API 可能產生額外費用，請留意帳戶用量與模型可用性。

## 隱私與安全

- 不要提交 `.env`、Secrets、API Key、管理者密碼或私人資料。
- 不要將含有移工個資、身分證件或其他敏感資訊的文件放入公開 Repository。
- 公開展示時應使用虛構或已去識別化的示範資料。
- 影片發布前應確認來源、翻譯、肖像及素材使用權。

## License

目前尚未指定開源授權。未經授權聲明前，請勿假設本專案可自由再散布或商業使用。
