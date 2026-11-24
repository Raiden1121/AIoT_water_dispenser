# AIoT 智慧飲水機實作計畫

> 2026-11-21。此計畫取代 2026-11-03 的硬體與功能假設。實作與驗收狀態以 [roadmap](../../roadmap.md) 及各項測試紀錄為準。共 9 Phase、29 Tasks；**本次只撰寫計畫**，不啟動實作流程，也不自動提交、部署或操作實體水泵。

## 分階段詳細計畫

本文件保留共同架構、硬體缺口、資料契約及 29 項工作的總覽。**每個 Phase 的可執行步驟與逐 Task 驗收，以以下獨立文件為準**；同一 Task 只由一份詳細計畫負責。這些文件仍是規劃，不表示已實作或已通過真機驗收。

| Phase | 詳細計畫 | 獨立 Tasks |
| --- | --- | --- |
| 0 | [現況、實物盤點與安全關卡](2026-11-21-00-foundation.md) | P0-T01～T03 |
| 1 | [人臉辨識與穩定使用者身分](2026-11-21-01-identity.md) | P1-T01～T03 |
| 2 | [飲水紀錄資料庫](2026-11-21-02-data.md) | P2-T01～T03 |
| 3 | [Mock Hardware 與控制狀態機](2026-11-21-03-simulated-control.md) | P3-T01～T03 |
| 4 | [FastAPI 與網頁](2026-11-21-04-web.md) | P4-T01～T03 |
| 5 | [Raspberry Pi 5 部署](2026-11-21-05-pi-deployment.md) | P5-T01～T03 |
| 6 | [感測器、泵與 LCD 實體介面](2026-11-21-06-hardware.md) | P6-T01～T05 |
| 7 | [完整系統整合與復原](2026-11-21-07-integration.md) | P7-T01～T03 |
| 8 | [測試、帶水驗收與期末 Demo](2026-11-21-08-acceptance-demo.md) | P8-T01～T03 |

## 1. Executive Summary

延續現有 YuNet + SFace 與私有人臉 SQLite，建立穩定 `people.id → users.id` 對應、唯一出水事件、可模擬的安全控制狀態機、本人／管理員唯讀網站，最後在 Raspberry Pi 5 8GB 完成感測器、LCD、5V USB 水泵、硬體停泵與帶水驗收。Mac 測試、Pi 電氣測試及帶水測試必須分別報告。

## 2. Current Project Assessment

2026-11-21 起始盤點：`raspberry_pi/recognition/` 有照片註冊、YuNet 偵測、SFace 特徵與 Mac 即時相機 GUI；8 項既有 `unittest` 通過。私有人臉 DB 有 `people(id,name)`、`face_embeddings(id,person_id,source_name,embedding,created_at)`，`user_version=0`，不可對它執行測試遷移或註冊。`raspberry_pi/api/`、`raspberry_pi/control/`、`web/` 起初只有 README；`raspberry_pi/web/`、根目錄 `superpowers/specs/` 與 `superpowers/plans/` 不存在。舊 README、架構、硬體、roadmap 與 2026-11-03 文件寫有 LBPH、訪客出水、12V 泵等過時假設。Pi 5 尚無經驗證的環境、相機效能、GPIO 與帶水證據。

## 3. Confirmed Hardware and Missing Components

使用者於 2026-11-24 回報目前持有：Pi 5 8GB ×1、USB Camera ×1、E18-D80NK ×1、2.8 吋 SPI LCD TFT ×1、YF-S401 ×1、水管 1 m ×3、HC-SR04 ×1、PIR ×1、5V USB 沉水泵 ×1、FL-3FF-S-Z 完整繼電器模組 ×1。完整盤點見 [`docs/hardware.md`](../../hardware.md)。這是持有狀態的使用者回報；板版、接腳、供電、輸出電位、繼電器模組規格、泵電流及安全切斷仍待實物資料與量測驗證。舊版 12V 泵與指定 MOSFET 不沿用為本專案硬體。

| 待確認／補購項目 | 優先 | 原因與放行條件 |
| --- | --- | --- |
| 所有器材實物型號、板背照片、資料表、接頭與線序 | 阻塞 | 同名模組的電氣特性可能不同；未核對前不畫可施工接線圖。 |
| Pi 5 合適電源與馬達專用 5V USB 電源 | 阻塞 | 馬達啟動電流未知；不能由 GPIO 供電，也不能假定 Pi USB 埠可供泵。依實測電流及 Pi 周邊負載選型。 |
| FL-3FF-S-Z 模組的馬達負載適用性、感性負載／過流保護及合適接頭 | 阻塞 | 使用者回報已有模組 ×1；須核對完整模組電路、觸發電位、DC 馬達啟動電流額定與失電預設。獨立逾時監督與實體停泵仍需另行確認；不得照搬舊 MOSFET 型號。 |
| 獨立脈波逾時監督電路與直接切斷泵電源的實體停泵開關 | 阻塞 | 程式卡住、Pi 失電或控制脈波停止時仍須切斷並鎖定；假負載量測切斷延遲後才可帶水。 |
| 輸入電位轉換／分壓與必要的上拉、下拉元件 | 阻塞 | Pi 5 GPIO 是 3.3V 邏輯，不可直接輸入 5V；對 E18、PIR、HC-SR04 Echo、YF-S401 各自量測 Pi 輸入端。 |
| 指定示範杯、固定杯架、水箱、管路接頭、防濺外殼與接水盤 | 高 | 固定 HC-SR04 與杯口幾何，隔離水和電子設備，才能重複驗證水位停泵。 |
| 量杯或秤、萬用電表、無水假負載 | 高 | 用來量電位、流量誤差及斷電停泵；可借用，不假定已具備。 |
| LCD 背光驅動、脈波計數補強、漏水偵測 | 條件式 | 只有在板型、CPU 負載或漏水風險實測顯示需要時再選型。 |

## 4. System Architecture

```mermaid
flowchart LR
  PIR --> R[獨立 YuNet/SFace 工作程序]
  Camera --> R
  FDB[(唯讀人臉 DB)] --> R
  R -->|有時效的 person_id／Unknown／多人| I[身分對應]
  UDB[(應用 SQLite)] --> I
  I -->|有效 user_id| C[唯一控制程序與狀態機]
  E18 --> H[Real／Mock Hardware Port]
  HC-SR04 --> H
  YF-S401 --> H
  H --> C
  C -->|泵命令及健康脈波| S[預設斷開開關＋獨立監督]
  Stop[實體停泵] --> S
  S --> Pump[專用 5V USB 泵]
  C --> LCD
  C --> UDB
  C --> Status[唯讀狀態快照]
  Status --> API[FastAPI]
  UDB --> API
  API --> Web[本人／管理員網頁]
```

`IdentityObservation(person_id|None, face_count, observed_monotonic, confidence, status)` 只在單臉、過門檻、未過期及帳號啟用時產生 `user_id`。控制器讀 `SensorSnapshot(cup_present|None, level_cm|None, flow_pulses_total, sampled_monotonic, faults)`；GPIO 完全位於 `HardwarePort`。辨識結果通道容量 1，只留最新結果；AI 推論不能阻塞安全控制。出水期間 `user_id` 固定。LCD 顯示姓名／Unknown、杯位、水位、出水 mL、故障；網頁顯示本人紀錄、統計和設備狀態，管理員可查全部紀錄，沒有啟泵 API 或原始影像。

## 5. Hardware Interface and Power Plan

先核對 LCD 控制晶片、解析度、SPI／CS／DC／RST／背光及觸控腳位，SPI0 GPIO10／9／11／8／7 僅是候選保留，不是接線指示。再配置 E18、PIR、HC-SR04、YF-S401、馬達使能與監督脈波，逐腳記 BCM 與實體位置並量測 Pi 輸入端低於 3.3V。E18 的輸出極性／開路或推挽、YF-S401 供電／脈波／有效流量範圍、PIR 供電、HC-SR04 Echo 轉換及 LCD 驅動均待實物確認。馬達路徑為「專用 5V → 保護／實體停泵 → 預設斷開開關 → 泵」，只在健康控制迴圈持續送脈波時由獨立監督允許。失電、卡住或逾時時硬體須切斷並避免自動續抽；`finally` 不能替代此保護。先無水假負載，通過後才帶水。

## 6. Database and API Design

既有人臉 DB 唯讀。新 `data/water_dispenser.sqlite3` 以 `PRAGMA user_version` 做交易式 migration：v1 `users(id,username,display_name,password_hash,role,active,face_person_id UNIQUE NULL)`；v2 `dispense_sessions(session_id UUID PK,user_id,started_at_utc,ended_at_utc,status,pulses,volume_ml NULL,stop_reason)` 與 `fault_events`。啟泵前成功建立 `running`；停泵後以同一 UUID 冪等結算；重啟未完成事件標 `interrupted` 且不計統計。僅 `completed` 且正水量計入以 `ended_at_utc` 換算 `Asia/Taipei` 的每日總量。DB 不可用時禁泵；出水中寫入失敗時先停泵鎖定。

端點：`POST /login`、`POST /logout`、`GET /api/device/status`、`GET /api/me/summary?day=YYYY-MM-DD`、`GET /api/me/dispenses?start=...&end=...&limit=...&offset=...`、`GET /api/admin/dispenses?user_id=...`。密碼採版本化 Argon2id；簽署工作階段每次重新查帳號啟用狀態；一般使用者不得看到他人資料。

## 7. Control State Machine

`SAFE_OFF` 自檢與人工安全放行後進 `IDLE`；單人有效身分、穩定杯位、有效且未達線水位才進 `ARMING`；建立 DB session 後再查安全輸入，才進 `DISPENSING`。水位到線正常停泵；移杯、讀值失效、無流量、超時、流量硬上限或停機提前停泵。`COOLDOWN` 先停泵再結算殘留脈波，須移杯才可重新開始；`FAULT` 鎖定且人工重設。Unknown／多人／停用／過期結果不得開始。安全餘量須滿足「停水線以上容量 > 最大流速 × 最壞切斷延遲 + 管路殘留量」。若 HC-SR04 在固定杯架不能穩定辨識水位線，停止自動帶水 Demo。

## 8. Phase-by-Phase Implementation Tasks

下表每列包含工作、依賴、檔案、I/O、測試／DoD、風險、硬體與 Mac 可行性。驗證指令只在檔案與環境就緒後執行；真機驗收需要人工紀錄。每 Task 可獨立審查，沒有自動提交。

| Task | 依賴；檔案 | 具體實作、輸入→輸出、驗證與 DoD；風險／應對；硬體／Mac |
| --- | --- | --- |
| P0-T01 現況與新版設計 | 無；`README.md`、`docs/architecture.md`、`docs/roadmap.md`、`docs/superpowers/specs/2026-11-03-water-dispenser-design.md` | 逐處標明新需求優先並修正 LBPH、訪客出水、12V。以程式與本計畫→一致文件；`git diff --check` 且人工核對完成。風險舊計畫被誤讀→入口明示。硬體否，Mac 可。 |
| P0-T02 實物與腳位盤點 | P0-T01；`docs/hardware.md`、`docs/wiring.md` | 核對實物、資料表、電壓、電流、輸出極性，先保留 LCD 再排 GPIO；輸出無衝突 BCM／實體腳位表。`pinout` 輔助，萬用電表量輸入端。未知不接線。硬體需要，Mac 可先建表。 |
| P0-T03 安全與校正程序 | P0-T02；`docs/safety-gates.md`、`docs/calibration-protocol.md` | 建電氣→假負載→帶水關卡、最壞延遲及校正原始表；`git diff --check` 且關卡可判通過／失敗。風險缺實測→欄位留空。硬體驗收需要，Mac 可寫程序。 |
| P1-T01 穩定人臉介面 | P0-T01；`raspberry_pi/recognition/face_store.py`、`identity.py`、`live_recognize.py`、`tests/recognition/test_face_adapter.py` | 用暫存 DB 測單臉、Unknown、相近分數、多人與追蹤交錯；唯讀輸入→含 `people.id` 的觀測，CLI 保持可用；`python -m unittest discover -s tests/recognition -v`。風險舊姓名殘留→無臉立即清租約。硬體否，Mac 可。 |
| P1-T02 使用者 DB v1 | P0-T01；`pyproject.toml`、`raspberry_pi/api/db.py`、`passwords.py`、`migrations/001_users.sql`、`tests/api/test_users.py` | 暫存庫測重跑、唯一鍵、停用與 Argon2id；輸入 DB 路徑→users v1。`python -m unittest discover -s tests/api -v`。兩庫無跨庫 FK→綁定前核對 face ID。硬體否，Mac 可。 |
| P1-T03 身分對應時效 | P1-T01/T02；`raspberry_pi/api/manage_users.py`、`raspberry_pi/recognition/provider.py`、`tests/recognition/test_identity_provider.py` | 本機命令綁 `people.id`；過期、多人、停用、換人均拒絕或清除。輸入 observation→有效 user_id／原因；辨識測試通過。姓名不作主鍵。硬體否，Mac 可。 |
| P2-T01 事件 DB v2 | P1-T02；`raspberry_pi/api/migrations/002_sessions.sql`、`models.py`、`tests/api/test_migrations.py` | 暫存 DB 測 UUID／FK／狀態／非負值及舊版本升級；輸出 sessions/faults，未完成量為 NULL；API 測試通過。風險遷移中斷→交易與備份。硬體否，Mac 可。 |
| P2-T02 冪等事件 | P2-T01；`raspberry_pi/api/repository.py`、`tests/api/test_session_repository.py` | `begin/finish/recover` 測重送、衝突、DB 鎖及崩潰；同 UUID 永遠一筆，停泵後結算。API 測試通過。風險寫入延遲→短逾時並優先停泵。硬體否，Mac 可。 |
| P2-T03 統計查詢 | P2-T02；`raspberry_pi/api/statistics.py`、`tests/api/test_statistics.py` | 測台灣午夜、零量、未完成、分頁；輸入 UTC 事件→正確日總 mL 與次數；API 測試通過。風險時區錯→UTC 邊界轉換。硬體否，Mac 可。 |
| P3-T01 Port 與 Mock | P1-T03/P2-T01；`raspberry_pi/control/ports.py`、`models.py`、`mock_hardware.py`、`tests/control/test_mock_hardware.py` | 建感測快照、泵／監督／LCD Port 與可注入故障的 Mock；輸入虛擬時間→可重播輸出；`python -m unittest discover -s tests/control -v`。風險真機偏差→共用契約。硬體否，Mac 可。 |
| P3-T02 狀態機 | P3-T01；`raspberry_pi/control/state_machine.py`、`config.py`、`config/device.example.toml`、`tests/control/test_state_machine.py` | 先測 Unknown、多人、抖動、移杯、到線、過期、無流量、超時、上限；輸入租約／快照／時間→狀態與命令。控制測試通過，故障皆停泵。未校正真機設定拒啟泵。硬體否，Mac 可。 |
| P3-T03 Mock 服務 | P3-T02/P2-T02；`raspberry_pi/control/service.py`、`tests/integration/test_mock_dispense.py` | DB 建檔→再啟泵→定期檢查→先停泵後結算；虛擬時間重播正常及故障，僅一事件。`python -m unittest discover -s tests/integration -v`。例外殘留→軟體停泵及硬體監督分開驗。硬體否，Mac 可。 |
| P4-T01 登入角色 | P1-T02；`raspberry_pi/api/app.py`、`auth.py`、`web/templates/login.html`、`tests/api/test_auth.py` | 測登入失敗、停用、登出、過期；帳密→簽署 session，每次 DB 核權，無自助註冊；API 測試通過。密鑰留本機，cookie HttpOnly/SameSite。硬體否，Mac 可。 |
| P4-T02 紀錄／狀態 API | P4-T01/P2-T03；`raspberry_pi/api/routes.py`、`schemas.py`、`tests/api/test_routes.py` | 實作第 6 節端點、日期分頁驗證、本人隔離及過期狀態；API 測試與 OpenAPI 吻合。無 GPIO／人臉資料端點。硬體否，Mac 可。 |
| P4-T03 網頁 | P4-T02；`web/templates/dashboard.html`、`admin.html`、`web/static/styles.css`、`app.js`、`tests/api/test_pages.py` | 本機靜態資源顯示今日量、歷史、離線、管理員畫面；頁面測試與 Mac 瀏覽器檢查。風險輪詢過密→約 1 秒可調。硬體否，Mac 可。 |
| P5-T01 Pi 環境 | P1–P4；`pyproject.toml`、`docs/deployment.md`、`tests/deploy/test_environment.py` | Pi 64-bit OS/venv 測 OpenCV YuNet/SFace ONNX、FastAPI、GPIO Zero lgpio/SPI；輸出版本鎖定；`cat /etc/os-release`、`python3 --version`。Mac 版本不得當 Pi 證據。硬體 Pi 需要。 |
| P5-T02 無頭辨識／效能 | P5-T01/P1-T03；`raspberry_pi/recognition/worker.py`、`benchmark.py`、`tests/recognition/test_worker.py`、`docs/performance.md` | PIR 喚醒辨識；結果通道留最新值；Pi 量 FPS/p95/CPU/拔相機，`python -m raspberry_pi.recognition.benchmark --camera 0 --seconds 60`。AI 慢不得阻塞控制。硬體 Pi/相機需要，Mac 可測程序。 |
| P5-T03 自啟動 | P5-T01/P3-T03/P4-T02；`raspberry_pi/main.py`、`deploy/aiot-control.service`、`deploy/aiot-web.service`、`docs/runbook.md`、`tests/deploy/test_startup.py` | 缺設定、DB 不通及重啟先 SAFE_OFF；Pi `systemctl status aiot-control aiot-web` 及重開機驗。不可自動續抽。硬體 Pi 需要，Mac 可 Mock。 |
| P6-T01 硬體停泵 | P0-T02/T03；`docs/wiring.md`、`docs/safety-gates.md`、`docs/power-test.md` | 依泵電流選型，以假負載驗證斷電、卡住、脈波停止、實體開關；輸出測得切斷延遲與鎖定紀錄。缺器材不得帶水。硬體必需，Mac 不可實測。 |
| P6-T02 杯位／PIR／水位 | P6-T01/P3-T01；`raspberry_pi/control/real_sensors.py`、`tests/control/test_real_sensors.py`、`docs/calibration-protocol.md`、`docs/calibration.md` | 依程序核對極性／Echo 電位／斷線；固定杯架重複測水位與水柱干擾；輸出有時效 snapshot。控制測試及 `docs/calibration.md` 原始實測紀錄。回波不穩則阻止帶水。硬體必需。 |
| P6-T03 流量 | P6-T01/P3-T01；`raspberry_pi/control/flow_meter.py`、`tests/control/test_flow_meter.py`、`docs/calibration-protocol.md`、`docs/calibration.md` | 依程序測脈波漏計、溢位、空轉；至少三組重複量測加獨立樣本，輸出 `pulses_per_liter`；各次誤差 ≤±10%。硬體必需，Mac 可測演算法。 |
| P6-T04 Real Pump | P6-T01/P3-T02；`raspberry_pi/control/real_pump.py`、`tests/control/test_real_pump.py`、`docs/power-test.md` | GPIO 真機後端僅受控制程序使用；健康控制迴圈送監督脈波；初始化／例外先關，假負載再帶水。`finally` 不能替代 P6-T01。硬體必需，Mac 可測假 GPIO。 |
| P6-T05 SPI LCD | P0-T02/P3-T01；`raspberry_pi/control/lcd.py`、`tests/control/test_lcd.py`、`docs/wiring.md` | 依實際控制晶片選驅動；顯示狀態且 SPI 卡住不能阻塞停泵；Pi 驗 `/dev/spidev*` 和人工畫面。硬體必需，Mac 可測顯示模型。 |
| P7-T01 完整流程 | P5-T03/P6-T02～T05；`raspberry_pi/main.py`、`raspberry_pi/control/service.py`、`tests/integration/test_full_flow.py` | Mock→假負載→短時帶水→完整出水；相機、身分、杯位、水位、流量、LCD、DB 一對一。整合測試及真機紀錄。硬體最終必需。 |
| P7-T02 狀態同步 | P7-T01/P4-T03；`raspberry_pi/control/status.py`、`raspberry_pi/api/status.py`、`web/static/app.js`、`tests/integration/test_status.py` | 原子更新唯讀快照，過期顯示 offline；測控制/Web/LCD 停止及姓名隔離。硬體 Pi 最終需要，Mac Mock 可。 |
| P7-T03 故障恢復 | P7-T01/T02；`raspberry_pi/control/recovery.py`、`raspberry_pi/api/repository.py`、`tests/integration/test_recovery.py` | 測相機、感測、DB、控制重啟與失電；故障鎖定，未完成不計統計，重啟不續抽。硬體 Pi 最終需要，Mac 可模擬。 |
| P8-T01 自動與辨識驗收 | P7-T03；`tests/integration/test_fault_matrix.py`、`tests/recognition/test_policy.py`、`docs/acceptance.md` | `python -m unittest discover -s tests -v`；現場 3 已註冊＋3 未註冊各 10 次，受控集零錯認、已註冊正確認出目標 ≥90%。小樣本不得泛化。現場硬體需。 |
| P8-T02 帶水安全驗收 | P8-T01/P6-T01；`docs/acceptance.md`、`docs/calibration-protocol.md`、`docs/calibration.md`、`docs/power-test.md` | 依校正程序驗收指定杯連續 ≥10 次不溢、每次 ±10%；移杯、故障、卡住、失電、實體停泵均測切斷與無自動續抽；輸出量測／影片位置。硬體必需，Mac 不可。 |
| P8-T03 Demo | P8-T02；`docs/demo.md`、`docs/acceptance.md`、`README.md`、`docs/roadmap.md` | 完整演練 ≥2 次，展示安全開機、PIR、辨識、出水、LCD、Web、Unknown 禁泵、實體停泵；失敗項標未完成。硬體必需。 |

### Task 檔案與驗證索引

上表的縮寫檔名以此處完整相對路徑為準。下列指令是**未來完成該 Task 後**才執行；文件及電氣關卡若沒有安全的通用命令，須以量測表與人工檢查驗收。Mac 欄「部分」表示只能完成模擬、文件或演算法，不能宣稱真機通過。

| Task | 預計新增／修改的完整相對路徑 | 可執行驗證指令；實體硬體／Mac |
| --- | --- | --- |
| P0-T01 | `README.md`、`docs/architecture.md`、`docs/roadmap.md`、`docs/superpowers/specs/2026-11-03-water-dispenser-design.md` | `git diff --check` 加逐頁核對；否／是 |
| P0-T02 | `docs/hardware.md`、`docs/wiring.md` | Pi 的 `pinout` 僅輔助；實物資料表與萬用電表紀錄為準；是／部分 |
| P0-T03 | `docs/safety-gates.md`、`docs/calibration-protocol.md` | `git diff --check` 加關卡逐項審閱；最後放行需硬體／部分 |
| P1-T01 | `raspberry_pi/__init__.py`、`raspberry_pi/recognition/__init__.py`、`raspberry_pi/recognition/face_store.py`、`raspberry_pi/recognition/identity.py`、`raspberry_pi/recognition/live_recognize.py`、`tests/recognition/test_face_adapter.py` | `python -m unittest discover -s tests/recognition -v`，再跑既有 8 項；否／是 |
| P1-T02 | `pyproject.toml`、`raspberry_pi/api/__init__.py`、`raspberry_pi/api/db.py`、`raspberry_pi/api/passwords.py`、`raspberry_pi/api/migrations/001_users.sql`、`tests/api/test_users.py` | `python -m unittest discover -s tests/api -v`；否／是 |
| P1-T03 | `raspberry_pi/api/manage_users.py`、`raspberry_pi/recognition/provider.py`、`tests/recognition/test_identity_provider.py` | `python -m unittest discover -s tests/recognition -v`；否／是 |
| P2-T01 | `raspberry_pi/api/migrations/002_sessions.sql`、`raspberry_pi/api/models.py`、`tests/api/test_migrations.py` | `python -m unittest discover -s tests/api -v`；否／是 |
| P2-T02 | `raspberry_pi/api/repository.py`、`tests/api/test_session_repository.py` | `python -m unittest discover -s tests/api -v`；否／是 |
| P2-T03 | `raspberry_pi/api/statistics.py`、`tests/api/test_statistics.py` | `python -m unittest discover -s tests/api -v`；否／是 |
| P3-T01 | `raspberry_pi/control/__init__.py`、`raspberry_pi/control/ports.py`、`raspberry_pi/control/models.py`、`raspberry_pi/control/mock_hardware.py`、`tests/control/test_mock_hardware.py` | `python -m unittest discover -s tests/control -v`；否／是 |
| P3-T02 | `raspberry_pi/control/state_machine.py`、`raspberry_pi/control/config.py`、`config/device.example.toml`、`.gitignore`、`tests/control/test_state_machine.py` | `python -m unittest discover -s tests/control -v`；否／是 |
| P3-T03 | `raspberry_pi/control/service.py`、`tests/integration/test_mock_dispense.py` | `python -m unittest discover -s tests/integration -v`；否／是 |
| P4-T01 | `raspberry_pi/api/app.py`、`raspberry_pi/api/auth.py`、`web/templates/login.html`、`tests/api/test_auth.py` | `python -m unittest discover -s tests/api -v`；否／是 |
| P4-T02 | `raspberry_pi/api/routes.py`、`raspberry_pi/api/schemas.py`、`tests/api/test_routes.py` | `python -m unittest discover -s tests/api -v`；否／是 |
| P4-T03 | `web/templates/dashboard.html`、`web/templates/admin.html`、`web/static/styles.css`、`web/static/app.js`、`tests/api/test_pages.py` | `python -m unittest discover -s tests/api -v` 加 Mac 瀏覽器人工檢查；否／是 |
| P5-T01 | `pyproject.toml`、`docs/deployment.md`、`tests/deploy/test_environment.py` | Pi 的 `cat /etc/os-release`、`python3 --version` 和環境測試；Pi 需要／Mac 只可準備 |
| P5-T02 | `raspberry_pi/recognition/worker.py`、`raspberry_pi/recognition/benchmark.py`、`tests/recognition/test_worker.py`、`docs/performance.md` | `python -m unittest discover -s tests/recognition -v`；Pi 再跑 `python -m raspberry_pi.recognition.benchmark --camera 0 --seconds 60`；Pi＋USB Camera 需要／部分 |
| P5-T03 | `raspberry_pi/main.py`、`deploy/aiot-control.service`、`deploy/aiot-web.service`、`docs/runbook.md`、`tests/deploy/test_startup.py` | `python -m unittest discover -s tests/deploy -v`；Pi 安裝後 `systemctl status aiot-control aiot-web` 及重開機檢查；Pi 需要／部分 |
| P6-T01 | `docs/wiring.md`、`docs/safety-gates.md`、`docs/power-test.md` | 無安全通用命令；假負載電壓、電流、切斷延遲及鎖定紀錄；是／否 |
| P6-T02 | `raspberry_pi/control/real_sensors.py`、`tests/control/test_real_sensors.py`、`docs/calibration-protocol.md`、`docs/calibration.md` | `python -m unittest discover -s tests/control -v` 加真機原始讀值與輸入端電位紀錄；是／部分 |
| P6-T03 | `raspberry_pi/control/flow_meter.py`、`tests/control/test_flow_meter.py`、`docs/calibration-protocol.md`、`docs/calibration.md` | `python -m unittest discover -s tests/control -v` 加至少三組重複量測與獨立樣本；是／部分 |
| P6-T04 | `raspberry_pi/control/real_pump.py`、`tests/control/test_real_pump.py`、`docs/power-test.md` | `python -m unittest discover -s tests/control -v` 加假負載／短時帶水紀錄；是／部分 |
| P6-T05 | `raspberry_pi/control/lcd.py`、`tests/control/test_lcd.py`、`docs/wiring.md` | `python -m unittest discover -s tests/control -v`；Pi 查 `/dev/spidev*` 並逐畫面驗收；是／部分 |
| P7-T01 | `raspberry_pi/main.py`、`raspberry_pi/control/service.py`、`tests/integration/test_full_flow.py` | `python -m unittest discover -s tests/integration -v` 加真機一對一事件紀錄；最後驗收需硬體／部分 |
| P7-T02 | `raspberry_pi/control/status.py`、`raspberry_pi/api/status.py`、`web/static/app.js`、`tests/integration/test_status.py` | `python -m unittest discover -s tests/integration -v` 加 Pi LCD／網頁狀態人工核對；最後驗收需硬體／部分 |
| P7-T03 | `raspberry_pi/control/recovery.py`、`raspberry_pi/api/repository.py`、`tests/integration/test_recovery.py` | `python -m unittest discover -s tests/integration -v` 加真機故障矩陣；最後驗收需硬體／部分 |
| P8-T01 | `tests/integration/test_fault_matrix.py`、`tests/recognition/test_policy.py`、`docs/acceptance.md` | `python -m unittest discover -s tests -v` 加現場辨識表；現場驗收需硬體／Mac 單元與 Mock 可 |
| P8-T02 | `docs/acceptance.md`、`docs/calibration-protocol.md`、`docs/calibration.md`、`docs/power-test.md` | 無安全通用命令；量杯、電氣及故障實測表；是／否 |
| P8-T03 | `docs/demo.md`、`docs/acceptance.md`、`README.md`、`docs/roadmap.md` | 依腳本現場完整演練至少兩次；是／Mac 可先撰寫腳本 |

校正文件採固定分工：`docs/calibration-protocol.md` 保存程序、判定式和空白表單；P6/P8 建立的 `docs/calibration.md` 保存實際硬體批次、原始量測與審核結果。空白表單或程序完成不代表實機關卡通過。

## 9. Testing and Verification Strategy

Mac：既有／新增單元測試、暫存 DB migration、Mock 控制、API 權限與瀏覽器。Pi：64-bit OS、模型、USB Camera、推論負載、電位、SPI、systemd 與假負載。帶水：固定杯架、流量校正、停水線、斷電與監督切斷。`python -m unittest discover -s tests -v` 只證明軟體，不能宣稱真機安全。

## 10. Safety and Risk Analysis

Pi 失電或控制崩潰／卡住：預設斷開開關與獨立脈波監督切泵；Unknown／多人／過期：不建 session；杯位、水位、流量失效：禁泵或立即停泵；DB 不可寫：啟泵前拒絕，出水中先停泵且不得顯示已儲存；LCD／Web 故障不得阻塞安全控制；水與電子設備隔離並備實體停泵。固定 `user_id` 代表他人接手杯子可能歸錯，Demo 必須限制單人操作。

## 11. Dependency and Critical Path

軟體：P0-T01 → P1 → P2 → P3 → P4 → P5。硬體：P0-T02/T03 → P6-T01 → P6-T02～T05。P7 合流，P8 才能宣稱最終可用。缺馬達安全電源／監督、器材電氣規格、HC-SR04 幾何可靠性及 Pi 5 相容測試，均阻塞帶水 Demo，但不阻塞 Mac 的 DB、Mock 與網頁。

## 12. MVP Scope

單一已註冊臉、自動啟泵、Unknown 禁泵、指定杯架與杯、水位線停泵、E18 杯位、YF-S401 取水量、硬體停泵、LCD、唯一事件、本人／管理員唯讀網站、Pi 重啟安全與受監看的 Demo。

## 13. Optional Features

漏水感測、不同杯款、網站管理帳號、自訂取水量、手機 App、公開網路與無人值守均不屬 MVP。若感測或脈波實測失敗，先回報選型，不默認替代硬體已具備。

## 14. Final Demo Acceptance Criteria

已註冊單人完成 PIR→辨識→放杯→出水→水位停泵→LCD→一筆 DB 紀錄→Web 更新。Unknown／多人禁泵。指定杯連續 ≥10 次無溢出且各次取水量誤差 ≤±10%；受控辨識集零錯認，已註冊正確認出目標 ≥90%。移杯、感測故障、無流量、超時、DB 不可寫、崩潰／卡住、Pi 失電、實體停泵均有停泵證據；重啟不續抽、不重複事件。Mac、Pi 與帶水證據分開。

## 15. Suggested Development Order

先 P0-T01 修正舊文件，並並行盤點 P0-T02。等器材時完成 Phase 1～4 的 Mac 核心。Pi 到手先 P5；帶水前必過 P6-T01 的獨立停泵假負載關卡。最後 P7、P8。

## 16. 實作進度總表（2026-11-21 起始基線）

| 範圍 | 起始狀態 | 證據／缺口 |
| --- | --- | --- |
| Mac 照片註冊、YuNet + SFace、Unknown GUI | 已完成初步開發 | 程式與 8 項單元測試；Mac 相機成功依使用者回報，Pi 未驗。 |
| user_id、事件 DB、Mock 控制、API、網頁 | 尚未開始 | 起始時各目錄只有 README。 |
| E18、PIR、HC-SR04、YF-S401、LCD、5V 泵的規格／腳位 | 待確認 | 缺實物電位、板型及校正。 |
| Pi、硬體停泵、帶水 Demo | 硬體阻塞 | 缺安全驅動／監督及真機證據。 |
