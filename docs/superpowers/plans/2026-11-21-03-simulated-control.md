# Phase 3：Mock Hardware 與控制狀態機 Implementation Plan

> **僅供未來逐 Task 實作。** 此 Phase 的 Mock 不能視為 GPIO、硬體監督或帶水安全驗收。

**Goal：** 在 MacBook 不接硬體的情況下，重播安全啟停、故障、唯一事件與冷卻防重啟流程。

**Architecture：** 控制狀態機只讀身分與感測快照，回傳命令意圖；`HardwarePort` 封裝真實或模擬輸入輸出；`ControlService` 執行「DB 先建檔 → 再啟泵」「先停泵 → 再結算」。辨識與 API 沒有 GPIO 參照。

**Tech Stack：** Python dataclass／Protocol、`time.monotonic`、SQLite repository、`unittest`、虛擬時鐘。

**Spec：** [總計畫](2026-11-21-aiot-water-dispenser-implementation.md)第 4、7、10 節；[Phase 1](2026-11-21-01-identity.md) `IdentityDecision`；[Phase 2](2026-11-21-02-data.md) session repository。

## Global Constraints

- Unknown、多人、過期身分、未綁定或停用帳號不能形成啟泵命令。
- PIR 只提示辨識工作程序醒來，不是狀態機的啟泵條件。
- 啟泵時固定 `user_id`；出水中人臉消失或換人不改歸屬，也不單獨觸發停泵。
- 杯子移開、讀值失效、無流量、超時、硬上限、緊急停止均產生停泵；停止後須移杯再開始。
- 真機設定缺任何實測安全值時拒絕啟泵；測試值只供 Mock。
- 硬體監督脈波只能由健康的安全控制迴圈發出，不能交給無條件背景 thread。

## Review Focus

1. DB 建檔失敗卻已啟泵：P3-T03 測泵命令仍為 off。
2. 感測快照時間戳過期或倒退：P3-T02 測 fail closed。
3. 杯子抖動造成連續開關：P3-T02 測穩定時間與移杯後重啟。
4. 出水中換人臉造成歸屬漂移：P3-T02 固定 `user_id` 測試。
5. 狀態機拋例外卻仍維持監督脈波：P3-T03 測脈波停止、泵 off 意圖及故障鎖定。

## 檔案責任圖與介面

| 檔案 | 責任 |
| --- | --- |
| `raspberry_pi/control/models.py` | `SensorSnapshot`、`ControlInput`、`ControlDecision`、`DisplayState`、狀態列舉 |
| `raspberry_pi/control/ports.py` | `HardwarePort` Protocol：`read_snapshot()`、`set_pump(bool)`、`pulse_watchdog()`、`render(DisplayState)` |
| `raspberry_pi/control/mock_hardware.py` | 可注入杯位、水位、PIR、脈波、斷線與虛擬時間的 Mock |
| `raspberry_pi/control/config.py` | `ControlConfig` 驗證安全設定；真機模式不可接受缺值 |
| `raspberry_pi/control/state_machine.py` | `Controller.step(input: ControlInput) -> ControlDecision`，不碰 DB 或 GPIO |
| `raspberry_pi/control/service.py` | 串接狀態機、repository 與 Hardware Port，唯一執行泵命令 |

`SensorSnapshot` 欄位固定為 `cup_present: bool | None`、`level_cm: float | None`、`flow_pulses_total: int`、`sampled_monotonic: float`、`faults: frozenset[str]`。`ControlInput` 固定帶 `identity`、`sensors`、`now_monotonic`、`safety_ready`、`session_ready`、`emergency_stop`、`reset_requested`。`ControlDecision` 固定帶 `state`、`pump_on`、可空 `begin_user_id`、可空 `stop_reason`、可空 `fault_code`、`watchdog_healthy`。`session_ready` 只能在 repository 成功建立固定 UUID 後由服務傳入。

### Task P3-T01：Hardware Port 與可重播 Mock

**目的與需求：** 讓狀態機和服務只依賴介面；Mock 在沒有 Pi GPIO 套件的 Mac 上可控制時間和故障。

**相依：** P1-T03、P2-T01 的型別契約。**實體硬體：** 否。**MacBook：** 可完成。

**檔案：** 新增 `raspberry_pi/control/__init__.py`、`raspberry_pi/control/ports.py`、`raspberry_pi/control/models.py`、`raspberry_pi/control/mock_hardware.py`、`tests/control/__init__.py`、`tests/control/test_mock_hardware.py`；更新 `raspberry_pi/control/README.md`、`docs/roadmap.md` 及本 Task 執行紀錄。

**輸入 → 輸出：** 注入的杯位、水位、PIR、累計脈波、虛擬單調時間與故障 → 同一快照、受控泵命令、監督脈波與 LCD 更新紀錄。

- [x] **Step 1：先寫契約測試。** 相同注入序列重播兩次，快照與泵命令序列相同；可注入 `cup_present=None`、`level_cm=None`、斷線、過期及讀取拋例外，並核對虛擬延遲與脈波倒退。
- [x] **Step 2：驗證紅燈。** 執行 `.venv/bin/python -m unittest discover -s tests/control -v`；預期新 `raspberry_pi.control.mock_hardware` 尚無而匯入失敗。
- [x] **Step 3：定義小介面與 Mock。** GPIO 實作延後至 P6；獨立 `WakeSignalPort` 提供只用於辨識喚醒的 PIR 訊號，不擴充 `SensorSnapshot`；匯入 Mock 不載入 `lgpio` 或 `gpiozero`。泵命令與監督脈波分開記錄。
- [x] **Step 4：綠燈。** 控制測試依輸出快照、泵命令、監督脈波及畫面更新驗證，不只確認 Mock 函式被呼叫。

**DoD：** Mac 可完整重播同一硬體輸入序列；真機後端未被載入；控制邏輯可替換 Port。

**風險與應對：** Mock 可能過度理想化；將斷線、虛擬延遲後的舊樣本、讀取例外及脈波倒退納入契約測試。虛擬延遲不模擬真實執行緒卡住；P6 Real Port 須沿用相同快照語意，控制服務的阻塞／逾時隔離留待 P3-T03 驗證。

#### P3-T01 執行紀錄（2026-11-22）

- 新增 `SensorSnapshot`、`ControlState`、`ControlInput`、`ControlDecision`、`DisplayState` 等不可變資料型別，供後續 P3-T02 狀態機與 P3-T03 服務共用。
- 新增 `HardwarePort`（快照讀取、泵命令、監督脈波、LCD 更新）與獨立 `WakeSignalPort`。PIR 不加入狀態機安全快照，符合「PIR 只喚醒辨識，不授權出水」的全域規則。
- 新增 `VirtualClock` 與 `MockHardware`：可注入未知／舊快照、故障標記、脈波倒退、感測器斷線、讀取例外、PIR 喚醒及虛擬延遲；延遲前進模擬單調時鐘但不等待真實時間。泵輸出、監督脈波和 LCD 更新有獨立可檢查紀錄，初始泵狀態為關。
- 新增 13 項契約測試，含相同序列重播一致、感測資料不被更新時間或正規化、故障集合複製為不可變型別、錯誤與斷線傳遞、泵與監督輸出分離、LCD 渲染狀態及虛擬時間的明確比對，以及獨立 Python 行程確認匯入 Mock 不載入 `gpiozero`／`lgpio`。測試不操作 GPIO，也不需實體硬體。
- 驗證：`.venv/bin/python -m unittest discover -s tests/control -v`（13 項通過）；`.venv/bin/python -m unittest discover -s tests -v`（93 項通過）；`.venv/bin/python -m compileall -q raspberry_pi tests` 與 `git diff --check` 通過。沒有 Pi、GPIO 或實體硬體驗收。
- 審查／後續邊界：reviewer 指出原重播測試未對 LCD 渲染輸出做明確期望值斷言；已新增獨立測試檢查渲染狀態與時間戳。`ControlState` 與 `ControlInput`／`ControlDecision` 型別先於 P3-T02 建立，讓狀態機依固定介面實作；狀態轉移、安全判斷、真實執行緒阻塞及 Real Hardware 均不在 P3-T01 範圍。Mock 延遲只以虛擬時間推進模擬，不宣稱驗證 Python 執行緒卡住或硬體看門狗效果。

### Task P3-T02：純邏輯安全狀態機

**目的與需求：** 把啟泵／停泵決策和 GPIO 分離，所有不可信輸入都能明確禁泵或停泵。

**相依：** P3-T01、P2-T01。**實體硬體：** 否。**MacBook：** 可完成。

**檔案：** 新增 `raspberry_pi/control/state_machine.py`、`raspberry_pi/control/config.py`、`config/device.example.toml`、`tests/control/test_state_machine.py`；修改 `raspberry_pi/control/__init__.py`、`raspberry_pi/control/README.md`、`docs/roadmap.md`、本 Task 執行紀錄與 `.gitignore`。`.gitignore` 忽略本機實測設定 `config/device.toml`。

**輸入 → 輸出：** `ControlInput` + `ControlConfig` → `ControlDecision`；狀態為 `SAFE_OFF`、`IDLE`、`ARMING`、`DISPENSING`、`COOLDOWN`、`FAULT`。

- [x] **Step 1：先寫啟動測試。** 開機 `SAFE_OFF/pump_off`；自檢通過且杯子已移開才進 `IDLE`。只有有效單人身分、杯位穩定、水位有效且未達線時進 `ARMING`，回 `begin_user_id` 且泵仍 off。
- [x] **Step 2：寫停泵測試。** 從 `DISPENSING` 分別注入到線、移杯、杯位或水位過期／無效、脈波倒退、無流量、超時、最大脈波、緊急停止；每種都要求 `pump_on=False`，故障型停因進 `FAULT`。已建 session 但仍在 `ARMING` 時取消，也須輸出一次終止原因供服務結算。
- [x] **Step 3：寫身分與冷卻測試。** Unknown／多人不能 `ARMING`；出水中換臉不改固定 `user_id`；到線後進 `COOLDOWN`，同一杯停留不重啟；移杯且滿足冷卻時間才可返回 `IDLE`。
- [x] **Step 4：驗證紅燈並實作。** 先跑 `.venv/bin/python -m unittest discover -s tests/control -v`；實作 `Controller.step` 與設定驗證。`ControlConfig` 需 `cup_stable_s`、`sensor_max_age_s`、`level_stop_cm`、有效距離上下界、`max_dispense_s`、`max_pulses`、`no_flow_timeout_s`、`cooldown_s`、`pulses_per_liter`；real 模式所有值都必須明確提供且須標記校正完成，mock 測試值只在明確的 mock 設定中使用。
- [x] **Step 5：綠燈與邊界核對。** 控制測試對 sensor age 恰等於／超過門檻、脈波恰等於／超過上限、租約到期邊界與安全故障分別設斷言。另驗證 session 在啟泵前取消只結算一次、出水中的脈波倒退鎖定故障、出水前的脈波計數器重啟不會卡住 `SAFE_OFF`。獨立 Python 行程確認匯入 Controller 不會載入 SQLite／GPIO 函式庫；完整測試通過。

**DoD：** 所有安全分支輸出停泵；未建立 session 前不輸出開泵；冷卻期間無重複啟動；真機設定缺值拒絕啟泵。

**風險與應對：** 超音波瞬時雜訊可能誤停或誤啟；啟動用穩定窗口，故障與移杯則優先保守停泵；時間一律單調時鐘。

#### P3-T02 執行紀錄（2026-11-22）

- 新增 `ControlConfig`，涵蓋杯位穩定時間、感測器最大樣本年齡、水位停止門檻與有效範圍、最長出水時間、單次脈波硬上限、無流量逾時、冷卻時間及 `pulses_per_liter`。沒有填入任何實測硬體值；範本中的 real 模式預設未校正且欄位全空，只有明確提供數值的 mock 設定可供軟體測試。
- 新增 `Controller.step(ControlInput) -> ControlDecision`，以 `SAFE_OFF → IDLE → ARMING → DISPENSING → COOLDOWN` 及鎖定 `FAULT` 執行純邏輯決策。必須先有有效身分租約、穩定杯位及有效水位，再收到 `session_ready` 才開泵；出水時固定 `active_user_id`。停止原因只在本次決策回傳，方便後續服務單次結算。
- 安全檢查涵蓋 Unknown／多人／過期租約、杯位穩定窗口、感測範圍／未知／過期／未來／倒退、出水中流量計倒退、無流量、時間上限、脈波硬上限、緊急停泵、人工重設及冷卻移杯條件；故障輸出一律泵關並鎖定。資料庫已確認建立 session 但仍在 ARMING 時若條件失效，也只回傳一次結算原因。HC-SR04 距離依 sensor-to-water 定義，`level_cm <= level_stop_cm` 表示到達停水線；實際方向與數值仍須依 P6 實物校正。
- 新增 `IdentityLease` 結構介面，讓控制模型不必載入 `recognition.provider`（該模組同時包含 SQLite 身分查詢）；匯入狀態機不會載入 SQLite、`gpiozero` 或 `lgpio`。狀態機不執行資料庫、GPIO、執行緒或硬體操作。
- 新增 35 項設定及狀態機測試；控制測試共 48 項、完整測試共 128 項通過。另驗證 `config/device.example.toml` 可解析，`config/device.toml` 被 `.gitignore` 忽略；`compileall` 與 `git diff --check` 通過。所有測試都在 MacBook 使用 Mock，沒有 Pi／GPIO／實體泵驗收。
- 邊界：`Controller` 只輸出軟體命令意圖；P3-T03 仍須保證短逾時的 session 建立／中止流程不會阻塞停泵，P6 Real Pump 必須拒絕 mock 或未校正設定，且須另驗硬體層級停泵。真實感測器方向、門檻與脈波係數均未驗證。

### Task P3-T03：模擬控制服務與唯一紀錄串接

**目的與需求：** 在完整 Mock 路徑驗證真正的操作順序，並讓辨識／DB 慢操作不能延誤停泵。

**相依：** P3-T02、P2-T02、P1-T03。**實體硬體：** 否。**MacBook：** 可完成。

**檔案：** 新增 `raspberry_pi/control/service.py`、`tests/integration/test_mock_dispense.py`。

**輸入 → 輸出：** Mock Port、`IdentityDecision`、暫存 DB、虛擬時間 → 一次完整出水事件、泵命令序列、監督脈波與狀態更新。

- [ ] **Step 1：先寫正常全流程測試。** 控制器進 `ARMING` 時以固定 UUID `begin_session`；成功後重新讀安全快照並以 `session_ready=True` 進 `DISPENSING`；到線先輸出泵 off，再 `finish_session`，同 UUID 僅一筆。
- [ ] **Step 2：寫失敗序列測試。** Unknown／多人不建 session；DB 建檔失敗不啟泵；移杯、過期感測、狀態機拋例外或停泵後 DB 失敗先停泵且進故障；停止後不發健康監督脈波。
- [ ] **Step 3：驗證紅燈。** 執行 `python -m unittest discover -s tests/integration -v`，預期服務介面尚無而失敗。
- [ ] **Step 4：實作服務順序。** 控制迴圈非阻塞取最新身分；DB 開始操作有短逾時且在開泵前；出水中每圈先檢安全快照；LCD 工作佇列與辨識工作不占用安全迴圈；僅健康迴圈送監督脈波。
- [ ] **Step 5：綠燈與重播。** 重跑整合測試，對同一輸入重播比較事件數、停泵原因及命令順序；再跑 `python -m unittest discover -s tests -v`。

**DoD：** Mock 下正常與故障流程可重播，DB 一次出水一筆；泵命令順序符合安全要求；未將 Mock 成功宣稱為硬體保護。

**風險與應對：** Python 例外能發軟體停泵，但卡住／失電時無法保證；P6-T01 的獨立硬體監督仍是實際出水必要前置。
