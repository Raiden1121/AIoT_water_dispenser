# 資料核心與 API

本目錄目前提供獨立應用 SQLite 資料庫的 v2 schema、UTC 資料型別及 Argon2id 密碼雜湊：

- `db.py` 以交易方式依序套用 `001_users.sql` 與 `002_sessions.sql`；既有 v1 app DB 會在下次開啟時升級至 `user_version=2`。預設資料庫位置為 `data/water_dispenser.sqlite3`；呼叫端也可指定暫存路徑。正式資料庫尚未建立或預先填入帳號。
- `passwords.py` 封裝密碼雜湊與驗證，不儲存明文密碼。
- `manage_users.py` 提供本機建立、停用及綁定帳號命令。建立帳號使用 `getpass` 互動輸入密碼；綁定時要求明確提供人臉 DB 路徑，唯讀確認 `people.id` 有可用特徵後再更新 app DB。
- `migrations/001_users.sql` 定義使用者資料表及欄位約束。
- `migrations/002_sessions.sql` 定義 `dispense_sessions`、`fault_events`、索引、外鍵與資料限制。未知取水量保留 `NULL`；故障事件可關聯出水 session，也可記錄與 session 無關的設備故障。
- `models.py` 提供 session／故障處理狀態、停水原因及固定 `YYYY-MM-DDTHH:MM:SS.ffffffZ` 格式的 UTC 時間轉換；六位微秒精度讓 SQLite 文字排序與時間先後一致。
- `repository.py` 提供交易式 `begin_session`、`finish_session` 與 `recover_incomplete_sessions`。只有首次建立 session 的 `begin_session` 回傳 `True`；相同 UUID 與內容重送回傳 `False`，避免重試被視為新的啟泵授權。結算內容重送必須完全一致，衝突會拒絕；故障事件與 session 結算在同一交易提交。服務啟動時可將殘留 `running` 事件恢復為 `interrupted/restart`，水量維持 `NULL`。
- `statistics.py` 提供唯讀的每日取水統計、本人歷史、管理員歷史與故障查詢。統計日採 `Asia/Taipei`，資料範圍轉為 UTC 左閉右開；只加總已完成且水量大於零的 session。歷史排序穩定，分頁大小最多 100 筆，日期區間最多 366 天；此日期限制約束查詢時間範圍，不代表資料列掃描上限。未篩選的管理員歷史／故障查詢目前沒有時間起始索引；資料量擴大前應以新 migration 補索引，不能回頭修改已套用的 v2 migration。

此應用資料庫與既有人臉特徵資料庫分離。`face_person_id` 僅保存外部 `people.id` 對應值，不建立跨庫外鍵。`IdentityProvider` 每次解析都以獨立唯讀連線重新查詢綁定與 `active` 狀態，不沿用呼叫端的 SQLite 交易快照；Unknown、多人、無臉、相機錯誤、未來或過期觀測均拒絕並回傳 `user_id=None`；辨識租約長度由呼叫端設定。`open_app_db()` 會拒絕套用 app migration 至含有 `people` 與 `face_embeddings` 的既有人臉資料庫，`bind` 也拒絕相同、符號連結或硬連結的 app／face DB。資料統計、登入與本人／管理員唯讀紀錄 API 均有本機測試；正式 app DB 尚未建立，Pi 控制程序的真實設備狀態 reader 尚未接入。

## 本機帳號管理

從專案根目錄以虛擬環境執行。`--app-db` 放在子命令之前；省略時使用 `data/water_dispenser.sqlite3`。建立帳號不接受命令列密碼參數，終端機會提示輸入兩次：

```bash
python -m raspberry_pi.api.manage_users create \
  --username ada --display-name "Ada" --role user
```

綁定需要已註冊且至少有一筆人臉特徵的 `people.id`。綁定命令只對指定 ID 做唯讀查詢，不讀取或解碼特徵向量：

```bash
python -m raspberry_pi.api.manage_users bind \
  --user-id 1 --person-id 7 \
  --face-db /path/to/faces_sface.sqlite3
```

停用帳號：

```bash
python -m raspberry_pi.api.manage_users disable --user-id 1
```

尚未建立正式帳號或正式 app DB。執行 `bind` 前須確認 `--face-db` 指向正確的私人資料庫；本次測試僅使用暫存資料庫。

出水事件與故障資料表、冪等的 begin／finish／restart repository、唯讀統計查詢、登入與 P4-T02 本人／管理員紀錄 API 已完成。統計模組本身沒有登入授權；API 路由將本人查詢固定使用登入者的 `user_id`，全體歷史查詢受管理員角色保護。repository 僅提供資料生命週期，不直接操作水泵；控制服務仍須負責先停泵再呼叫結算，並對資料庫錯誤鎖定出水。時間以 UTC `Z` 儲存，網站按 `Asia/Taipei` 日期統計；帳號由管理員建立。

## 網站登入與工作階段

- `create_app()` 建立 FastAPI app；啟動 lifespan 以 SQLite `mode=ro` 驗證既有 app DB，要求 schema `user_version=2`、必要的 `users` 欄位及 v2 資料表。API 不建立資料庫、不套用 migration；檔案不存在、schema 過舊或不相容時會拒絕啟動。先執行 `manage_users` 本機命令建立／升級資料庫及帳號，再啟動 API；不提供自助註冊。
- `GET /login` 提供本機登入表單；`POST /login` 接受 JSON `{ "username": "...", "password": "..." }`，回傳最小使用者資料並設 `aiot_session` cookie。未知帳號、錯誤密碼與停用帳號使用相同的 401 訊息。
- `GET /api/auth/me` 需要有效 session，提供登入者目前的 user ID、username、display name 與 role。共用 `get_current_user`／`require_role()` 依賴每次用唯讀 SQLite 連線重新查 `active` 與 role；停用及角色變更立即生效。
- `POST /logout` 需要有效 session 與 same-origin `Origin`，會撤銷 session 並清除 cookie。登入與登出皆拒絕缺少或不相符的 Origin。
- Cookie 為 HMAC 簽署的隨機 session ID，設 `HttpOnly`、`SameSite=Lax` 與 8 小時期限；本機 HTTP 預設不設 `Secure`，HTTPS 部署須建立 app 時設 `cookie_secure=True`。session 密鑰只從 `AIOT_SESSION_SECRET` 或 `create_app(session_secret=...)` 提供，至少 32 bytes，沒有預設密鑰。
- 目前 session 對照只存在單一 API 程序記憶體。服務重啟會使全部登入失效；部署多個 worker 前需改成共用 session store。API 啟動驗證和登入授權都使用唯讀 SQLite 連線，不修改 app schema 或讀取人臉特徵。

本機啟動前須先設定長度足夠的隨機密鑰，例如用 Python 產生後存入本機環境設定：

```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
export AIOT_SESSION_SECRET='將產生的值貼在此處'
```

## 唯讀紀錄與設備狀態 API

以下 GET 路由均需要有效登入並回 `Cache-Control: no-store`；`/api/me/*` 的 user ID 一律取自 session，不接受呼叫者指定。API 每次查詢另開 SQLite `mode=ro`／`query_only=ON` 連線，不建立資料列、套用 migration 或操作 GPIO。

| 路由 | 權限 | 輸入與回應 |
| --- | --- | --- |
| `GET /api/me/summary?day=YYYY-MM-DD` | 本人 | `day` 省略時使用 `Asia/Taipei` 今日；回傳日期、已完成且正取水量的次數與 mL。 |
| `GET /api/me/dispenses?start=YYYY-MM-DD&end=YYYY-MM-DD&limit=50&offset=0` | 本人 | 日期範圍含首尾，最多 366 天；頁面大小 1–100，預設 50，offset 預設 0。回傳紀錄列表、limit 與 offset。額外傳入 `user_id` 不會改變查詢對象。 |
| `GET /api/admin/dispenses?start=YYYY-MM-DD&end=YYYY-MM-DD&user_id=...&limit=50&offset=0` | 管理員 | 可查全部或以 `user_id` 篩選，日期與分頁限制同本人歷史。 |
| `GET /api/device/status` | 已登入 | 回傳線上狀態、控制狀態、更新時間、泵命令、故障碼、目前取水量與可見的 active user ID；不回傳姓名或人臉資料。 |

資料 API 對未登入回 401、一般使用者查管理員路由回 403、日期／分頁不合法回 422、SQLite 無法唯讀查詢回 503。紀錄項目只含 session ID、user ID、UTC 時間、事件狀態、脈波、取水量與停泵原因，不含密碼雜湊或人臉特徵。

`create_app(status_reader=...)` 可注入 `StatusReader.read()`。讀取器回傳 `DeviceStatusSnapshot` 或相同欄位的 mapping：`boot_id`、`sequence`、`updated_monotonic`、`updated_at_utc`、`state`、`pump_commanded_on`、`fault_code`、`current_volume_ml`、`active_user_id`。讀取器須排除舊 boot 的快照；API 預設以 5 秒 TTL 檢查單調時鐘年齡，並拒絕未來時間、未知狀態、泵命令與狀態不一致或格式錯誤。未注入讀取器、讀取失敗或快照過期／無效時仍回 200，但狀態為 `offline`、泵命令為 false，並清除目前取水量與 active user ID；這只表示控制快照，不代表實際馬達電源量測。Pi／控制程序的真實 status reader 由後續整合 Task 接入。

## 本人與管理員頁面

`GET /dashboard` 對一般使用者提供本人今日統計及歷史紀錄；管理員可在同頁看到通往管理員頁的導覽。`GET /admin` 只接受即時資料庫角色為 `admin` 的 session，提供依日期及可選 user ID 篩選的唯讀列表。沒有有效登入時兩頁都回 303 導向 `/login`；一般使用者直接開 `/admin` 回 403。登入成功後導向 `/dashboard`。

頁面資源由 `web/static/` 本機提供，不依賴 CDN。設備狀態預設每秒輪詢，分頁隱藏時暫停；API 回 offline、逾時或錯誤時會清除舊設備狀態。頁面不提供水泵控制；流量感測紀錄顯示為取水量。Pi 真實狀態 reader 尚未接入，尚未做 Pi 瀏覽器驗收。

資料模型及網站介面分別見 [資料核心計畫](../../docs/superpowers/plans/2026-11-21-02-data.md) 與 [網站計畫](../../docs/superpowers/plans/2026-11-21-04-web.md)。
