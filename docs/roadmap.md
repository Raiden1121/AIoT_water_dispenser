# 開發路線與進度

現行需求與設計以 [2026-11-21 總實作計畫](superpowers/plans/2026-11-21-aiot-water-dispenser-implementation.md) 及以下九份 Phase 詳細計畫為準。本表是逐 Task 進度入口；「已完成」只表示該 Task 的完成條件已有證據，不能把 Mac 測試當成 Pi 或帶水驗收。

## Phase 概要

| Phase | 詳細計畫 | 交付目標 | 目前狀態 |
| --- | --- | --- | --- |
| 0 | [現況、實物盤點與安全關卡](superpowers/plans/2026-11-21-00-foundation.md) | 新版文件入口、器材規格與安全驗收準備 | 部分完成：P0-T01 完成；P0-T02 已記錄使用者回報持有的 10 項設備，實物規格／量測與腳位仍待確認；P0-T03 程序文件完成，實體關卡尚未測試 |
| 1 | [人臉辨識與穩定身分](superpowers/plans/2026-11-21-01-identity.md) | 沿用 YuNet + SFace，建立可供控制使用的有效 `user_id` | 已完成（MacBook 軟體與暫存 DB 驗證；Pi 相容性尚未驗證） |
| 2 | [飲水紀錄資料庫](superpowers/plans/2026-11-21-02-data.md) | 使用者、冪等出水事件、異常與統計 | 軟體 Tasks 已完成（MacBook／暫存 SQLite）；Pi 部署與正式資料庫尚未驗證 |
| 3 | [Mock Hardware 與控制狀態機](superpowers/plans/2026-11-21-03-simulated-control.md) | 無實體硬體也可重播控制流程與安全故障 | 軟體 Tasks 完成（MacBook／Mock）；Real Hardware 與 Pi 尚未驗證 |
| 4 | [FastAPI 與網頁](superpowers/plans/2026-11-21-04-web.md) | 本人與管理員唯讀查詢及設備狀態 | 軟體 Tasks 已完成：P4-T01／T02／T03；Pi 實機部署與區網驗收仍待 Phase 5／8 |
| 5 | [Raspberry Pi 5 部署](superpowers/plans/2026-11-21-05-pi-deployment.md) | Pi OS、OpenCV／ONNX、相機效能與自動啟動驗證 | 待確認：Pi 與實際 USB Camera 的驗收條件尚未記錄 |
| 6 | [感測器與硬體控制](superpowers/plans/2026-11-21-06-hardware.md) | 硬體停泵、E18、PIR、HC-SR04、YF-S401 與 LCD | 硬體阻塞：已回報持有 FL-3FF-S-Z 繼電器模組；板型、控制相容性、馬達負載額定及獨立停泵安全仍待驗證 |
| 7 | [完整系統整合](superpowers/plans/2026-11-21-07-integration.md) | 辨識、出水、紀錄、LCD、網頁與故障恢復串接 | 硬體阻塞：須待 Pi 部署及 Phase 6 實體介面完成 |
| 8 | [測試、帶水驗收與期末 Demo](superpowers/plans/2026-11-21-08-acceptance-demo.md) | 故障矩陣、校正證據、最終展示腳本 | 硬體阻塞：須待整合、安全關卡與帶水測試 |

## Task 進度

| Task | 工作項目 | 狀態 | 證據或阻塞 |
| --- | --- | --- | --- |
| P0-T01 | 更新現況與新版設計入口 | 已完成 | 首頁、架構、roadmap 與舊 spec 入口已更新；連結及文件差異檢查通過。 |
| P0-T02 | 實物、電氣規格與腳位盤點 | 待確認 | 已建立 [硬體實物盤點](hardware.md) 與 [GPIO／訊號矩陣](wiring.md)；使用者於 2026-11-24 回報持有 10 項設備並提供 FL-3FF-S-Z 型號。各板背／標籤照片、資料表、供電與輸入電位量測、Pi pinout 核對及無衝突腳位分配仍待完成，未達電氣放行條件。 |
| P0-T03 | 安全關卡與校正程序 | 已完成（程序文件） | 已建立 [安全關卡](safety-gates.md) 與 [校正程序／空表](calibration-protocol.md)；沒有實物電氣、假負載或帶水量測結果，G0–G3 均未放行，實際讀值將另記於後續建立的 `docs/calibration.md`。 |
| P1-T01 | 穩定人臉識別介面 | 已完成 | 新增唯讀 Face Store 與 `IdentityObservation`；單人結果以 `people.id` 輸出，Unknown／多人／無臉無有效 ID；7 項新辨識介面測試及 9 項辨識回歸測試通過。 |
| P1-T02 | 使用者資料庫 v1 | 已完成 | 新增獨立 app DB v1 migration、Argon2id helper 與暫存 DB 測試；7 項 API 測試及 23 項整體測試通過，未建立正式 DB 或觸碰私人臉部 DB。 |
| P1-T03 | 身分對應與時效規則 | 已完成 | 新增本機 create／disable／bind 命令、只讀註冊 ID 查詢及每次使用新唯讀連線的 `IdentityProvider`；包含舊 WAL 快照停用、相同／別名 DB 隔離、時間邊界及 Unknown／多人拒絕測試。全套 50 項測試通過；Pi 5 尚未驗證。 |
| P2-T01 | 出水事件與故障 schema v2 | 已完成 | 新增交易式 v1→v2 migration、出水 session／故障事件表、外鍵、狀態與數值限制、固定六位微秒 UTC 模型及索引；含資料保留、重開、時間排序／範圍查詢、限制與部分 DDL 失敗回滾測試。完成當時 API 28 項及全套 59 項測試通過。 |
| P2-T02 | 冪等出水事件生命週期 | 已完成 | `SessionRepository` 以短 `busy_timeout` 和 `BEGIN IMMEDIATE` 建立／結算；相同請求冪等、UUID 衝突拒絕、故障與事件同交易記錄，並可將重啟殘留 session 恢復為 `interrupted/NULL`。P3-T03 另新增唯讀 `get_session()`，用於確認開始交易回應遺失後的確切 row 狀態。只用暫存 SQLite，尚未部署 Pi。 |
| P2-T03 | 今日、歷史與異常統計 | 已完成 | 新增 Asia/Taipei 日期統計、本人隔離歷史、管理員歷史／故障查詢、固定排序及分頁限制；9 項新測試、API 49 項及全套 80 項通過。只用暫存 SQLite；統計模組自身不含授權，P4-T02 路由已將本人查詢綁定登入者並限制管理員歷史 API。未篩選的管理員歷史／故障查詢目前沒有時間起始索引，資料量成長前應另以新增 migration 評估。 |
| P3-T01 | Hardware Port 與 Mock Hardware | 已完成 | 新增 SensorSnapshot／控制資料型別、HardwarePort 與 PIR WakeSignalPort、虛擬時鐘及可注入斷線／舊值／讀取錯誤的 Mock；13 項新控制測試及全套 93 項通過。MacBook／Mock 驗證；無 GPIO 或實體硬體驗收。 |
| P3-T02 | 純邏輯控制狀態機 | 已完成 | 新增可校驗的 `ControlConfig`、real 模式校正閘門、`SAFE_OFF` 至 `FAULT` 狀態機與設定範本；35 項新測試，控制測試共 48 項、全套 128 項通過。MacBook／Mock 驗證；沒有 SQLite／GPIO import，無 Pi 或實體硬體驗收。 |
| P3-T03 | 模擬控制服務與事件串接 | 已完成 | 新增 `ControlService`、最新身分／感測／顯示有界佇列、泵關後結算、begin／finish 不確定回應復原，以及資料庫提交後必須使用更新感測樣本的啟泵閘門；24 項整合測試涵蓋正常、重播、停用帳號下的 begin 重試與人工復原、DB commit 後回應遺失、感測阻塞／過期、緊急停泵與故障路徑。MacBook／Mock 與暫存 SQLite 驗證；沒有 Pi、GPIO 或實體泵驗收。 |
| P4-T01 | 登入與角色權限 | 已完成 | 新增 FastAPI app factory、帳密登入／登出與 `/api/auth/me`；HMAC 簽署 HttpOnly/SameSite cookie，session 有期限，停用／角色變更每次從 SQLite 即時讀取。API 啟動以唯讀連線驗證既有 v2 schema，缺庫或舊版拒絕啟動且不執行 migration。19 項 auth 路由測試、API 70 項及全套 173 項通過（Python 3.12、FastAPI 0.115.12）；本機 session 程序重啟即失效，多 worker 尚未支援。 |
| P4-T02 | 紀錄與設備狀態 API | 已完成 | 新增本人每日摘要／歷史、管理員歷史與唯讀設備狀態路由；`/api/me/*` 固定使用登入者 ID，日期範圍最多 366 天、limit 1–100；admin route 使用即時角色檢查。注入式 `StatusReader` 依單調時鐘 TTL 判 offline，過期／無效狀態不保留泵 on 或舊取水量。個人資料與狀態回應帶 `Cache-Control: no-store`。19 項新路由測試、API 89 項及全套 192 項通過（Python 3.12）；僅用暫存 SQLite／Mock，尚未接 Pi 狀態 reader。 |
| P4-T03 | 個人與管理員頁面 | 已完成 | 新增受登入／角色保護的 `/dashboard` 與 `/admin`，本機 CSS／JavaScript、台灣日期統計與歷史表格、管理員日期／user ID 篩選、分頁載入、離線狀態與背景分頁暫停輪詢；登入成功導向個人頁。6 頁面測試、2 個 JavaScript 查詢競態回歸測試、API 95 項及全套 Python 198 項通過；Playwright 本機測試資料人工檢視使用者／管理員、空／有資料、離線及 390px 手機版；未接 Pi 狀態 reader，尚未在 Pi 驗收。 |
| P5-T01 | Pi OS 與套件相容性 | 待確認 | Pi 5 可用狀態、OS 版本與套件組合尚未記錄。 |
| P5-T02 | USB Camera、無頭辨識與效能 | 待確認 | 依賴 P5-T01，並須在 Pi 和實際 USB Camera 上量測。 |
| P5-T03 | 自動啟動與重新啟動安全 | 待確認 | 依賴可執行控制／Web 服務及 Pi 部署環境。 |
| P6-T01 | 馬達電源與獨立停泵硬體 | 硬體阻塞 | 使用者回報已有 FL-3FF-S-Z 繼電器模組 ×1；其完整板型、3.3V 控制相容性、DC 馬達啟動負載與失電預設未確認。泵電流、獨立逾時監督、實體停泵與保護元件仍待驗證／補齊。 |
| P6-T02 | E18、PIR 與 HC-SR04 實體輸入 | 硬體阻塞 | 感測器實際板型、輸出電位、分壓／轉換方式及固定杯架回波尚未驗證。 |
| P6-T03 | YF-S401 脈波與流量校正 | 硬體阻塞 | 供電、脈波輸出、有效流量範圍及量杯校正資料尚未確認。 |
| P6-T04 | Real Pump Port 與監督脈波 | 硬體阻塞 | 依賴 P6-T01 的獨立硬體切斷測試；尚無經驗證的 GPIO 開關介面。 |
| P6-T05 | SPI LCD 顯示 | 硬體阻塞 | LCD 控制晶片、解析度、接腳、驅動程式與 GPIO 衝突尚未確認。 |
| P7-T01 | 相機至取水事件的完整流程 | 硬體阻塞 | 依賴 Pi 部署與 P6 感測／泵／LCD；尚無端到端整合。 |
| P7-T02 | 控制狀態、LCD 與網頁同步 | 硬體阻塞 | 依賴 P7-T01；目前沒有設備狀態服務或真機 LCD。 |
| P7-T03 | 故障鎖定與重啟復原 | 硬體阻塞 | 依賴整合服務及實機故障演練；尚未驗證。 |
| P8-T01 | 自動測試與辨識驗收資料集 | 硬體阻塞 | 自動測試仍待實作；現場辨識樣本與攝影機測試尚未執行。 |
| P8-T02 | 真機帶水與故障安全驗收 | 硬體阻塞 | 依賴 P6 硬體安全關卡；尚無假負載及帶水量測證據。 |
| P8-T03 | Demo 腳本與最終狀態審核 | 硬體阻塞 | 依賴前述驗收結果；尚無完整真機演練紀錄。 |

狀態意義：**已完成**表示 Task 完成標準已有證據；**尚未開始**表示尚無實作成果；**待確認**表示尚缺設備、型號或環境資訊；**硬體阻塞**表示該 Task 的完成驗收必須等待實體硬體或安全電氣證據。P0-T01 只完成文件同步，不代表其他 Phase 已開始。

## 證據邊界

- MacBook 上現有 YuNet + SFace 原型、7 項新介面測試及 9 項辨識回歸測試，不代表 Raspberry Pi 5 的 OpenCV／ONNX 相容、USB Camera 效能或 GPIO 已驗證。
- Mock 和單元測試不能替代 3.3V 輸入量測、馬達假負載停泵測試或帶水驗收。
- 只有固定杯架、實際泵與感測器的量測紀錄，才能證明水位停泵、取水量誤差和無溢出結果。
- 最新硬體清單及所有未知規格列於 [總實作計畫](superpowers/plans/2026-11-21-aiot-water-dispenser-implementation.md)；器材型號與實物狀態未確認前，不得畫可施工接線圖。
