# Instagram Reels 發布設定

本文件說明如何把新厝邊 AI 已完成人工審核的短影音，透過官方
**Instagram API with Unified Login** 發布到專案帳號 `@xincubian.ai`。

2026-12-28 新建立的 Meta App「XinCuBian AI」在後台只提供
**API setup with Unified login** 與 Facebook Login，不再提供 Instagram
Login 設定。Instagram Login 僅保留給既有 App；本專案程式因此預設
`INSTAGRAM_LOGIN_MODE=unified`，並保留
`INSTAGRAM_LOGIN_MODE=instagram` 作為舊 App 相容模式。

> 2026-12-28 已完成 Meta App、商家資產組合、Unified Login token 與
> GitHub Secrets 設定，workflow check mode 實測成功並確認帳號為
> `@xincubian.ai`。尚未實際發布 Reel；第一次發布前仍須人工確認影片。

## 架構與人工審核原則

```text
人工審核通過的 MP4
        │
        ├─ 主要路徑：Streamlit / CLI 直接上傳檔案
        │    resumable upload（rupload.facebook.com）
        │
        └─ 備選路徑：GitHub Actions + 公開 HTTPS video_url
             （Meta 伺服器自行下載）
        │
        ▼
Instagram API（Unified Login：graph.facebook.com）
        │  建立 Reels container → 等待處理完成 → media_publish
        ▼
@xincubian.ai
```

授權關係如下：

| 系統關係 | 用途 |
|---|---|
| Business portfolio ↔ Meta App / `@xincubian.ai` | 讓 App 與 Instagram 專業帳號在同一商業資產組合下被授權管理 |
| Unified Login configuration ↔ system user | 以 `instagram_basic`、`instagram_content_publish` 產生 Business Integration System User token |
| GitHub Actions ↔ GitHub Secrets | 在 workflow 執行時取得 system-user token 與 Instagram user ID |
| GitHub Actions ↔ Instagram API | 建立 media container、查詢處理狀態並發布 Reel |

本專案的原則不變：**AI 不代替管理者核准或發布。** workflow 只能手動
啟動，沒有排程或 push 自動發布；publish mode 還必須明確勾選
`human_confirmed`，否則會直接失敗、不會呼叫發布流程。

## 前置條件

- Instagram 帳號必須是 Creator 或 Business 專業帳號。
  `@xincubian.ai` 已切換為 Creator 帳號，類別為「教育」。
- 主要路徑是直接上傳本機 MP4/MOV：程式以 Meta resumable upload
  protocol 把檔案 bytes 送到 `rupload.facebook.com`，不需公開影片網址。
  檔案須為 `.mp4` 或 `.mov`、大於 0 且不超過 1 GB。
- 備選路徑仍支援公開 HTTPS `video_url`（GitHub Actions workflow 使用
  此路徑）。影片 URL 在 container 處理完成前必須持續可下載；Google
  Drive 分享頁、需要登入的連結、本機 `localhost` 都不符合。
- resumable upload 的 container 不送出 `share_to_feed`（Meta 未將其列為
  該模式支援參數）；`cover_url` 仍須是公開 HTTPS URL。
- 建議使用 MP4 或 MOV、直式 9:16，並在發布前確認畫面、聲音、字幕與
  封面。實際格式、長度與檔案大小限制以 Meta 當下文件為準。

直接上傳路徑不需要公開影片儲存空間。若使用 `video_url` 備選路徑，
不要把尚未公開、含個資或未授權素材的影片放在可猜測的公開網址。

## 建立 Meta App 與 Unified Login 授權

Meta 後台的選單名稱可能隨版本調整。以下描述的是必須達成的設定結果，
實際按鈕文字請以 Meta for Developers 當下畫面為準。

1. 使用專案管理者的真實 Facebook / Meta 個人帳號登入
   [Meta for Developers](https://developers.facebook.com/)，建立 App
   「XinCuBian AI」。不要另外建立 XinCuBian 專屬的 Facebook 個人帳號；
   App 應由管理者本人持有，之後身分驗證與救援才穩定。
2. App use case 選擇 **Manage messaging and content on Instagram**，
   並在 Instagram 設定中選擇 **API setup with Unified login**。新 App
   不要選 Facebook Login，也不要期待後台出現 Instagram Login；後者只
   保留給既有 App。
3. Unified Login 需要 **business portfolio（商業資產組合）**。建立或
   連結一個由管理者控制的 portfolio，確認 App 屬於／連結到該
   portfolio，並把 Instagram 專業帳號 `@xincubian.ai` 加入或連結到
   同一 portfolio。App、portfolio 與 IG 帳號不在同一管理範圍時，
   token 即使產生成功也可能無法讀取或發布該帳號。
4. 在 App roles / Instagram Testers 加入 `@xincubian.ai`。接著登入
   Instagram 網頁版，前往 **Settings → Website permissions →
   Apps and websites → Tester Invites**，接受 XinCuBian AI 的
   tester 邀請。邀請未接受前，不要反覆產生 token 猜測問題。
5. 在 Unified Login 建立 configuration，只勾選本專案需要的權限：
   - `instagram_basic`
   - `instagram_content_publish`

   不要額外申請訊息、留言或廣告等未使用權限；權限越少，審核與外洩
   風險越低。
6. 選擇 **Business Integration System User** token。若後台提供
   「does not expire／永不過期」選項，選該選項；實際是否提供與期限
   以建立 configuration 當下畫面為準。產生 token 後，立即直接貼到
   GitHub Secrets，不要貼到聊天、Issue、程式碼、README、截圖或
   workflow YAML，也不要先存到一般筆記。
7. 確認 configuration 授權的資產包含 `@xincubian.ai`。若後台要求
   選擇 business portfolio、Instagram 帳號或 system user，三者必須
   對應同一個專案管理範圍。

### 取得 Instagram user ID

`INSTAGRAM_USER_ID` 是 API 使用的 Instagram user ID，不是使用者名稱
`xincubian.ai`。Unified Login 的 check mode 會直接讀取
`GET /{INSTAGRAM_USER_ID}`，因此必須先從 Meta 後台取得 ID，不能像
舊 Instagram Login 一樣只靠 `/me` 反查。

可從下列位置取得，名稱可能隨後台版本調整：

- App Dashboard 的 Instagram / Unified Login 設定頁所列帳號 ID；
- business portfolio 中 `@xincubian.ai` 資產詳情；
- 產生 token 的 configuration / system user 授權資產清單。

把 ID 存入 GitHub Secret `INSTAGRAM_USER_ID` 後執行 check mode；
輸出應包含 `id`、`username: xincubian.ai` 與帳號名稱。若 username
不正確，立即停止，不要 publish。

本機檢查時也需要同時設定 token 與 user ID：

```bash
INSTAGRAM_LOGIN_MODE=unified INSTAGRAM_ACCESS_TOKEN='只在本機安全環境設定，不要寫入檔案或聊天' INSTAGRAM_USER_ID='從 Meta 後台取得的 ID' python instagram_publisher.py --check-account
```

在 shell 直接輸入 token 可能留下命令紀錄；正式操作應優先使用
GitHub Secrets 與 workflow 的 check mode。

### Token 到期與更新

Unified Login system-user token 的期限取決於建立 configuration 時的
選擇；若後台提供且已選「does not expire」，不適用舊 Instagram
Login long-lived token 約 60 天 refresh 的流程。若選的是有限期限，
必須在到期前重新產生 token、更新 GitHub Secrets，並重新執行 check
mode。無論期限為何，權限被撤銷、portfolio 資產被移除、system user
被停用或 App role 改變時，token 都可能失效。

不要改用 IG 密碼登入、cookie 或非官方自動化工具繞過授權。若懷疑
token 外洩，立即在 Meta 後台撤銷／重新產生並更新 GitHub Secrets。

### 舊 Instagram Login 相容模式

只有既有 App 已設定 Instagram Login 時，才設定：

```bash
INSTAGRAM_LOGIN_MODE=instagram
```

此模式使用 `graph.instagram.com`，check mode 讀取 `/me`，權限名稱為
`instagram_business_basic` 與 `instagram_business_content_publish`，
long-lived token 通常約 60 天到期並需 refresh。新建立的
「XinCuBian AI」App 不應使用此模式。

### App Review 與 Business Verification

只發布專案自己擁有或管理、且已加入同一 business portfolio 的
`@xincubian.ai` 時，通常可先以 Standard Access、tester 與 system
user 完成串接。若未來要讓其他組織或一般使用者授權自己的 Instagram
帳號發布，Meta 可能要求 Advanced Access、App Review 與 Business
Verification；在完成審核前，不要對外宣稱已支援第三方帳號發布。

## 設定 GitHub Secrets 與 Environment

在 GitHub repository 中建立下列 Secrets。名稱必須完全一致：

| Secret 名稱 | 內容 |
|---|---|
| `INSTAGRAM_ACCESS_TOKEN` | Unified Login 產生的 Business Integration System User token |
| `INSTAGRAM_USER_ID` | Meta 後台顯示的 `@xincubian.ai` Instagram user ID |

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
避免同時執行兩個 Instagram 發布工作。程式預設
`INSTAGRAM_LOGIN_MODE=unified` 與 `graph.facebook.com`，因此既有
workflow 不需新增 mode/host 欄位即可使用 Unified Login；不要把 token
寫進 workflow YAML。

## 直接上傳發布（主要路徑）

Streamlit 正式腳本模式合成 MP4 後，預覽下方有「發布到 Instagram
Reels」區：填 caption、保持 AI 生成標示、勾選人工確認後按
「直接上傳並發布 Reel」。虛構測試模式不可發布。憑證從環境變數或
Streamlit secrets 讀取（`.streamlit/secrets.toml`，切勿 commit）：

```toml
INSTAGRAM_ACCESS_TOKEN = "<system-user token>"
INSTAGRAM_USER_ID = "<instagram user id>"
```

CLI 直接上傳（憑證放環境變數）：

```bash
python instagram_publisher.py \
  --video-file outputs/reviewed/<id>/video.mp4 \
  --caption "中越雙語生活資訊" \
  --ai-generated
```

`--video-file` 與 `--video-url` 只能擇一。成功時輸出 `container_id`、
`media_id`，若 Meta 回傳 permalink 也會一併顯示。

## 本機 dry-run

dry-run 只驗證檔案／URL、caption 與 payload，不需要 token，也不會連網：

```bash
python instagram_publisher.py --dry-run \
  --video-file outputs/reviewed/<id>/video.mp4 \
  --caption "中越雙語生活資訊" --ai-generated

python instagram_publisher.py --dry-run \
  --video-url "https://media.example.com/reels/lesson-001.mp4" \
  --caption "中越雙語生活資訊" --ai-generated
```

可選參數：

- `--cover-url`：公開 HTTPS 封面圖片 URL。
- `--share-to-feed` / `--no-share-to-feed`：是否同時顯示於個人檔案 feed（僅 `--video-url` 模式）。
- `--video-file`：本機 MP4/MOV，直接上傳發布（與 `--video-url` 互斥）。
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

check mode 會先執行離線 unit tests，再以 Unified Login token 讀取
`GET /{INSTAGRAM_USER_ID}`。確認輸出的 `username` 是 `xincubian.ai`
後，才進行第一次發布。若帳號不正確，立即停止並檢查 token、
portfolio 資產與 user ID，不要繼續 publish。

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
| check mode 顯示其他 username | user ID 或 token 授權資產錯誤。停止發布，檢查 business portfolio、`@xincubian.ai` 資產與 Secrets。 |
| OAuth / permission error | token 過期或被撤銷、權限不足、tester 邀請未接受、App/portfolio 資產不一致，或帳號不是專業帳號。依序檢查 tester、configuration 的 `instagram_basic`／`instagram_content_publish` 與 system user。 |
| container `ERROR` | Meta 無法下載影片、URL 需要登入、格式不支援或檔案損壞。直接上傳時先檢查檔案規格；URL 模式先用無登入狀態測試 URL。 |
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
