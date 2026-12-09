# Pi 水流量 mL 顯示實作計畫（已執行，校正仍暫定）

2026-12-08 已完成本機實作與 62 項聚焦測試，部署到 Pi 並確認服務為 `active`、GPIO5 由服務持有、journal 輸出「估計裝水量 0 mL」。使用者已目視確認 LCD 顯示「估計裝水量 0 mL」。新量杯出水時，journal 逐秒更新，最終為 `262.4 mL`；使用者回報量杯與 LCD「基本上一模一樣」。量杯確切讀數未取得，因此數值誤差及正式校正驗收仍待後續量測。

## 目標與範圍

以 [2026-12-08 量杯紀錄](../../calibration.md)的暫定係數 `4611.666666666667 脈波/L`，讓 Pi LCD 在辨識交接後顯示本次估計裝水量 `mL`，並讓 Mac 終端機透過現有 `aiot-recognition.service` journal 即時看同一個 mL 值。網頁現有 `mL` 單位保留；本階段不建立 Pi 到網站的即時資料串接，也不改水泵控制。

## 既有路徑與需要處理的差異

- `flow_measurement.py` 的 `FlowSession.volume_ml()` 已實作 `ΔN × 1000 / K`；`lcd_display.py` 已有 mL 畫面。不再複製公式。
- 原 systemd unit 使用 `--flow-raw-gpio 5`，因此 LCD 曾顯示 `PULSES`；已切換為 `--flow-estimate-config /home/user/workspace/aiot-recognition/flow.toml`。
- 量杯 logger 用 `DigitalInputDevice(5, pull_up=None, active_state=True, bounce_time=None)`；正式 `FlowPulseCounter` 原用 `pull_up=False`，現已對齊輸入設定。仍須用真機出水確認脈波數可比。
- 現有 `FlowConfig.from_toml()` 要求 `calibration_confirmed = true`。由於目前只有一次獨立驗證、量杯精度未知，而且本體只標 `YF-S401`，不能直接把暫定係數標記為已確認校正。
- 獨立驗證 400 mL → 418.07 mL，誤差 +4.52%；前三次單次係數 4260.00、4635.00、4713.33 脈波/L，差異是否超出量測不確定度待確認。

## 設計選擇

1. **建議：明確的暫定估算模式。** 保留 `--flow-raw-gpio` 診斷模式與現有已校正 `--flow-config` 模式，另增加暫定係數配置／啟動模式。暫定模式仍呼叫同一個 `FlowSession`，但 LCD 和 journal 均顯示「估計」及 `mL`；絕不把 `calibration_confirmed` 寫成 `true`。正式完成校正後改用現有已校正模式。
2. 直接設定 `calibration_confirmed = true` 並啟用既有 mL 模式：改動較小，但現有證據不足以支持該標記，不建議。
3. 繼續只顯示脈波，待所有校正條件完成再切換：最保守，但無法滿足本次希望立即看到 mL 的需求。

## 實作步驟

1. 在 `flow_pulse.py` 將正式輸入設定與量杯 logger 對齊：GPIO5、上升沿、`pull_up=None`、`active_state=True`、無消抖；讓 `measure_flow_pulses.py` 繼續重用這個計數器。對應更新 `tests/test_flow_pulse.py`，確認建構參數及單調計數。
2. 在 `flow_measurement.py` 明確區分暫定估算與已確認校正的設定載入；僅正的有限係數與有效 BCM GPIO 可啟動，`calibration_confirmed=false` 不能意外進入已確認模式。換算公式仍只有 `FlowSession` 一份。補充暫定／已確認／無效配置的單元測試。
3. 在 `live_recognize.py` 使用同一個 `FlowSession` 值驅動 LCD 與 journal。估算模式 LCD 顯示「估計」和整數 `mL`；journal 進入計量時顯示 0 mL，流動時約每秒更新一次，返回待機前記最後一次 mL。原有 60 秒無脈波回待機、故障畫面與 PIR／相機交接規則保持不變。服務本身擁有 GPIO5，Mac 只追 journal，避免第二支 logger 搶佔 GPIO。
4. 在 `lcd_display.py` 增加清楚的估算標記，確定 240×320 畫面能容納 `mL` 數字；更新 LCD 渲染與主流程測試。原始脈波診斷畫面維持脈波單位，避免把診斷數值冒充體積。
5. 在 Pi 佈署這些檔案、暫定 `flow.toml` 和 service unit，保留 unit 既有相機／PIR 參數，只把流量參數切換至估算配置。先做語法、設定載入、服務啟動、journal 與無水 LCD 檢查；不啟動水泵。設定與 unit 留可回復的前版。
6. **要接水前先告知使用者。** 用一組新的量杯獨立樣本測試正式程式的 GPIO 脈波和 LCD／journal mL，停水後才比對實際 mL；由使用者目視確認實體 LCD。若計數、畫面或誤差不符，回復 raw 模式並查原因。
7. 將實測結果補到 `docs/calibration.md`。要轉為正式「已校正」模式，另需核對實際子型號／有效流量範圍、量杯精度、各工作條件重複量測與獨立誤差；符合 `docs/calibration-protocol.md` 後才設定 `calibration_confirmed=true`。

## 驗證與回復

- 本機：聚焦執行 flow 計數、設定、主流程與 LCD 測試；確認 `git diff --check`，不覆蓋目前 PIR 相關未提交修改。
- Pi：比對部署版本、`systemctl is-active`、`journalctl` 中的 mL 行及無水 0 mL；LCD 實際畫面由使用者確認。新的水量驗證須由使用者量杯讀數支持。
- 回復：恢復前版 unit 的 `--flow-raw-gpio 5` 及前版程式／資產，重新載入 systemd 並啟動；若服務持續故障則停止服務並回報實際錯誤，不讓失敗數值以 mL 顯示。
