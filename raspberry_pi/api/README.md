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

此應用資料庫與既有人臉特徵資料庫分離。`face_person_id` 僅保存外部 `people.id` 對應值，不建立跨庫外鍵。`IdentityProvider` 每次解析都以獨立唯讀連線重新查詢綁定與 `active` 狀態，不沿用呼叫端的 SQLite 交易快照；Unknown、多人、無臉、相機錯誤、未來或過期觀測均拒絕並回傳 `user_id=None`；辨識租約長度由呼叫端設定。`open_app_db()` 會拒絕套用 app migration 至含有 `people` 與 `face_embeddings` 的既有人臉資料庫，`bind` 也拒絕相同、符號連結或硬連結的 app／face DB。資料統計查詢已實作；登入 API 及 FastAPI 路由尚未實作。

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

出水事件與故障資料表、冪等的 begin／finish／restart repository 及唯讀統計查詢已完成；登入 API 及 FastAPI 路由仍待後續 Tasks。統計模組沒有登入授權，未來 API 必須只將本人查詢路由傳入登入者的 `user_id`，且只有管理員路由可呼叫全體歷史與故障查詢。repository 僅提供資料生命週期，不直接操作水泵；控制服務仍須負責先停泵再呼叫結算，並對資料庫錯誤鎖定出水。時間以 UTC `Z` 儲存，網站按 `Asia/Taipei` 日期統計；帳號由管理員建立。

資料模型及網站介面分別見 [資料核心計畫](../../docs/superpowers/plans/2026-11-21-02-data.md) 與 [網站計畫](../../docs/superpowers/plans/2026-11-21-04-web.md)。
