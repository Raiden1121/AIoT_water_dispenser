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

此應用資料庫與既有人臉特徵資料庫分離。`face_person_id` 僅保存外部 `people.id` 對應值，不建立跨庫外鍵。`IdentityProvider` 每次解析都以獨立唯讀連線重新查詢綁定與 `active` 狀態，不沿用呼叫端的 SQLite 交易快照；Unknown、多人、無臉、相機錯誤、未來或過期觀測均拒絕並回傳 `user_id=None`；辨識租約長度由呼叫端設定。`open_app_db()` 會拒絕套用 app migration 至含有 `people` 與 `face_embeddings` 的既有人臉資料庫，`bind` 也拒絕相同、符號連結或硬連結的 app／face DB。資料統計查詢與 FastAPI 登入 API 已有本機測試；飲水紀錄及設備狀態 API 尚待 P4-T02。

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

出水事件與故障資料表、冪等的 begin／finish／restart repository、唯讀統計查詢及 P4-T01 登入 API 已完成。統計模組本身沒有登入授權；後續 P4-T02 路由必須只將本人查詢傳入登入者的 `user_id`，且只有管理員路由可呼叫全體歷史與故障查詢。repository 僅提供資料生命週期，不直接操作水泵；控制服務仍須負責先停泵再呼叫結算，並對資料庫錯誤鎖定出水。時間以 UTC `Z` 儲存，網站按 `Asia/Taipei` 日期統計；帳號由管理員建立。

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

資料模型及網站介面分別見 [資料核心計畫](../../docs/superpowers/plans/2026-11-21-02-data.md) 與 [網站計畫](../../docs/superpowers/plans/2026-11-21-04-web.md)。
