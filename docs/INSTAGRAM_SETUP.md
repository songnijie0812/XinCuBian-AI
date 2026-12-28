# Instagram Reels 發布設定

本文件說明如何把新厝邊 AI 已完成人工審核的短影音，透過官方
**Instagram API with Instagram Login** 發布到專案帳號 `@xincubian.ai`。

> 目前程式與 GitHub Actions workflow 已完成離線測試，但尚未使用真實
> Instagram 憑證做 live 發布測試。第一次正式發布前，請先完成本文件的
> Meta App、GitHub Secrets 與 check mode 驗證。

## 架構與人工審核原則

```text
人工審核通過的 MP4
        │
        ▼
公開 HTTPS video_url（Meta 伺服器可直接下載）
        │
        ▼
GitHub Actions（手動 workflow_dispatch）
        │  讀取 GitHub Secrets 中的 Instagram token
        ▼
Instagram API（graph.instagram.com）
        │  建立 Reels container → 等待處理完成 → media_publish
        ▼
@xincubian.ai
```

授權關係如下：

| 系統關係 | 用途 |
|---|---|
| Meta / Instagram OAuth ↔ `@xincubian.ai` | 取得特定 Instagram 專業帳號的操作授權 |
| GitHub Actions ↔ GitHub Secrets | 在 workflow 執行時取得有效的 Instagram access token 與 user ID |
| GitHub Actions ↔ Instagram API | 建立 media container、查詢處理狀態並發布 Reel |

本專案的原則不變：**AI 不代替管理者核准或發布。** workflow 只能手動
啟動，沒有排程或 push 自動發布；publish mode 還必須明確勾選
`human_confirmed`，否則會直接失敗、不會呼叫發布流程。

## 前置條件

- Instagram 帳號必須是 Creator 或 Business 專業帳號。
  `@xincubian.ai` 已切換為 Creator 帳號，類別為「教育」。
- 影片必須放在 Meta 可直接下載的公開 HTTPS URL。Instagram Login 的
  content publishing 流程使用 `video_url`，不是把本機 MP4 直接上傳給
  GitHub Actions 後再轉交 Instagram。
- 影片 URL 在 container 處理完成前必須持續可下載。Google Drive 分享頁、
  需要登入的連結、本機 `localhost`、Streamlit 暫存檔路徑都不符合。
- 建議使用 MP4 或 MOV、直式 9:16，並在發布前確認畫面、聲音、字幕與
  封面。實際格式、長度與檔案大小限制以 Meta 當下文件為準。

公開影片儲存空間可依專案需求選擇物件儲存、CDN 或其他可提供直接檔案
URL 的服務。不要把尚未公開、含個資或未授權素材的影片放在可猜測的公開
網址；發布完成且 Instagram 處理結束後，再依保存政策決定是否移除暫存檔。

## 建立 Meta App 與 Instagram 授權

Meta 後台的選單名稱可能隨版本調整。以下描述的是必須達成的設定結果，
實際按鈕文字請以 Meta for Developers 當下畫面為準。

1. 使用專案管理者的 Facebook / Meta 帳號登入
   [Meta for Developers](https://developers.facebook.com/)，建立一個
   **Business** 類型的 App。App 名稱可使用 `XinCuBian AI` 或專案正式名稱。
2. 在 App 中加入 **Instagram** 產品，並設定
   **Instagram API with Instagram Login**（畫面也可能稱為
   Business Login for Instagram）。
3. 設定 Instagram 登入所需的 redirect URI。即使第一版主要由管理者手動
   取得 token，也應使用自己控制的 HTTPS 網址，不要使用來路不明的
   第三方 callback 服務接收授權碼。
4. 在 App roles / testers（或同等功能的名單）加入 `@xincubian.ai`
   對應的 Instagram 帳號，並由該帳號接受邀請。只發布自己擁有或管理的
   帳號時，Standard Access 通常足以進行開發與測試。
5. 授權時只申請本專案需要的權限：
   - `instagram_business_basic`
   - `instagram_business_content_publish`
6. 使用 `@xincubian.ai` 完成 Instagram OAuth 授權，取得 access token。
   若後台提供直接產生 token 的功能，也必須確認 token 對應的是
   `@xincubian.ai`，且包含上述權限。
7. 將短期 token 換成長期（long-lived）token 後再存入 GitHub Secrets。
   不要把 token 貼到聊天、Issue、程式碼、README 或 workflow YAML。

### 取得 Instagram user ID

`INSTAGRAM_USER_ID` 是 API 使用的 Instagram user ID，不是使用者名稱
`xincubian.ai`。取得 token 後，可用本專案的 check mode 查詢 `/me`：

```bash
INSTAGRAM_ACCESS_TOKEN='只在本機安全環境設定，不要寫入檔案或聊天' \
python instagram_publisher.py --check-account
```

check mode 不需要先知道 user ID；輸出中的 `user_id` 即應存入
`INSTAGRAM_USER_ID`，同時確認 `username` 是 `xincubian.ai`。在 shell
直接輸入 token 可能留下命令紀錄；正式操作應優先使用 GitHub Secrets 與
workflow 的 check mode，或使用不會記錄秘密的本機環境變數管理方式。

### Token 到期與更新

Instagram long-lived token 不是永久憑證，通常約 60 天到期，實際期限以
Meta 回傳與當下文件為準。本專案目前不會自動 refresh token，也不會自動
改寫 GitHub Secrets，因此管理者必須：

- 在 token 到期前依 Meta 流程 refresh 或重新授權；
- 把新 token 更新到 GitHub Secrets；
- 重新執行 workflow 的 check mode，確認帳號仍為 `@xincubian.ai`；
- 若 token 已過期、權限被撤銷或帳號角色被移除，重新完成授權，不要改用
  密碼登入、cookie 或非官方自動化工具繞過。

建議在專案行事曆設定到期前提醒。不要等到正式發布當天才第一次檢查。

### App Review 與 Business Verification

若只發布專案自己擁有或管理的 `@xincubian.ai`，通常可先用 Standard
Access 與 App role / tester 完成串接。若未來要讓其他組織或一般使用者
授權自己的 Instagram 帳號發布，Meta 可能要求 Advanced Access、
App Review 與 Business Verification；在完成審核前，不要對外宣稱已支援
第三方帳號發布。

## 設定 GitHub Secrets 與 Environment

在 GitHub repository 中建立下列 Secrets。名稱必須完全一致：

| Secret 名稱 | 內容 |
|---|---|
| `INSTAGRAM_ACCESS_TOKEN` | `@xincubian.ai` 的長期 Instagram access token |
| `INSTAGRAM_USER_ID` | check mode `/me` 回傳的 Instagram user ID |

workflow 使用名為 `instagram-production` 的 GitHub Environment。建議：

1. 在 repository 的 **Settings → Environments** 建立
   `instagram-production`。
2. 將上述 Secrets 放在該 Environment，或放在 repository Secrets。
   Environment Secrets 的範圍較小，通常較適合正式發布。
3. 若 GitHub 方案與 repository 設定支援，為
   `instagram-production` 加上 required reviewers，讓 workflow 在取得
   正式發布環境前再經過人工核准。
4. 不要把 Secrets 印到 workflow log，也不要新增會 `echo` 環境變數的
   debug step。

workflow 本身的權限只有 `contents: read`，並使用 concurrency guard，
避免同時執行兩個 Instagram 發布工作。

## 本機 dry-run

dry-run 只驗證 URL、caption 與 payload，不需要 token，也不會連網：

```bash
python instagram_publisher.py \
  --dry-run \
  --video-url "https://media.example.com/reels/lesson-001.mp4" \
  --caption "中越雙語生活資訊" \
  --ai-generated
```

`media.example.com` 只是範例。正式發布時必須換成 Meta 真的能下載的
公開 HTTPS 影片 URL。

可選參數：

- `--cover-url`：公開 HTTPS 封面圖片 URL。
- `--share-to-feed` / `--no-share-to-feed`：是否同時顯示於個人檔案 feed。
- `--ai-generated`：送出 `is_ai_generated=true`，標示 AI 生成內容。
- `--caption-file`：從 UTF-8 文字檔讀取 caption。
- `--poll-interval`、`--timeout`：查詢 container 狀態的間隔與逾時秒數。

caption 上限為 2,200 個字元。程式會拒絕非 HTTPS、localhost、私人 IP
literal 與包含帳號密碼的媒體 URL。

## 使用 GitHub Actions

進入 repository 的 **Actions → Publish Instagram Reel → Run workflow**。

### 1. 先執行 check mode

- `mode`：`check`
- 其他欄位可留空或維持預設。

check mode 會先執行離線 unit tests，再呼叫 Instagram `/me`。確認輸出
的 `username` 是 `xincubian.ai` 後，才進行第一次發布。若帳號不正確，
立即停止並檢查 token 來源，不要繼續 publish。

### 2. 人工確認後執行 publish mode

發布前逐項確認：

- 影片內容、繁體中文與越南語字幕／配音正確；
- 法律、醫療、居留、薪資、公共服務等事實已核對官方來源與適用對象；
- 來源、翻譯、肖像、音樂與素材使用權已確認；
- caption、hashtag、封面與公開範圍正確；
- 影片是 AI 生成或經 AI 修改時，`ai_generated` 保持開啟；
- `video_url` 不需登入即可下載，且會保留到 Instagram 處理完成。

workflow 欄位：

| 欄位 | 說明 |
|---|---|
| `mode` | 選 `publish` |
| `video_url` | 公開 HTTPS MP4 / MOV URL，必填 |
| `caption` | Reel 說明文字 |
| `cover_url` | 選填的公開 HTTPS 封面 URL |
| `share_to_feed` | 是否同時顯示於個人檔案 feed |
| `ai_generated` | 是否標示 AI 生成內容；本專案預設開啟 |
| `human_confirmed` | 必須明確勾選，代表已完成人工審核 |

workflow 會依序執行離線測試、人工確認檢查、建立 Reels container、
輪詢 `status_code`，等到 `FINISHED` 後才呼叫 `media_publish`。成功時
log 會顯示 `container_id`、`media_id` 與 `PUBLISHED`，但不會顯示 token。

若 workflow 逾時或失敗，不要立刻重跑發布。先確認 Instagram 上是否已
出現該 Reel、container 是否仍在處理，避免重複發布。container 通常有
有效期限；若已過期，重新確認影片與 caption 後再建立新的發布工作。

## AI 生成內容標示

本專案的影片可能包含 AI 生成或 AI 修改的畫面、語音與字幕，因此
workflow 的 `ai_generated` 預設為開啟，程式會在建立 container 時送出
`is_ai_generated=true`。只有在內容確實不是 AI 生成或 AI 修改、且管理者
確認不需要自我揭露時，才應關閉。Instagram 仍可能依其系統判斷加上
AI info 標籤；關閉此欄位不保證不顯示標籤。

## 常見錯誤

| 症狀 | 可能原因與處理 |
|---|---|
| 缺少 `INSTAGRAM_ACCESS_TOKEN` 或 `INSTAGRAM_USER_ID` | GitHub Secrets 名稱錯誤、放在錯誤 Environment，或 workflow 未取得核准。 |
| check mode 顯示其他 username | token 對應錯帳號。停止發布，重新以 `@xincubian.ai` 授權並更新 Secret。 |
| OAuth / permission error | token 過期、權限不足、App role 被移除，或帳號不是專業帳號。重新授權並確認兩個必要權限。 |
| container `ERROR` | Meta 無法下載影片、URL 需要登入、格式不支援或檔案損壞。先用無登入狀態測試 URL，再檢查影片規格。 |
| 等待 container 逾時 | Meta 處理較慢或影片較大。先查 Instagram 是否已發布，不要直接重跑。 |
| caption 太長 | 縮短到 2,200 字元以內。 |
| URL 被程式拒絕 | 必須是公開 HTTPS URL，不可使用 localhost、私人 IP 或含密碼的 URL。 |

## 安全規則

- 永遠不要 commit Instagram 密碼、access token、App Secret 或 `.env`。
- 不要把 token 貼到聊天、Issue、Pull Request、截圖或 workflow log。
- `.env.example` 只能放 placeholder；真實值只放本機安全環境或
  GitHub Secrets。
- 只使用官方 Instagram API；不要使用密碼登入、cookie、瀏覽器自動化
  或非官方套件繞過 Meta 授權。
- 定期檢查 Meta App roles、GitHub Environment reviewers 與 Secrets
  存取權限；成員離開專案後應移除其權限並視情況輪替 token。
- 若懷疑 token 外洩，立即撤銷或重新授權、更新 GitHub Secrets，並檢查
  `@xincubian.ai` 是否有未經核准的內容。

## 相關檔案

- `instagram_publisher.py`：官方 API client 與 CLI。
- `test_instagram_publisher.py`：不連網的 unit tests。
- `.github/workflows/publish-instagram-reel.yml`：手動發布 workflow。
- `.env.example`：本機環境變數名稱範例，不含真實憑證。
