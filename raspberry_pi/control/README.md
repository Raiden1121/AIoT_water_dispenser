# 出水控制模組

本目錄提供與 GPIO 分離的控制資料型別、Hardware Protocol、純邏輯狀態機和可重播 Mock。`HardwarePort` 描述感測快照讀取、馬達開關命令、獨立監督脈波及 LCD 更新；這些介面不代表實體 GPIO 或安全監督電路已實作。

- `models.py` 定義不可變的 `SensorSnapshot`、身分／控制輸入與輸出、控制狀態及 `DisplayState`。快照保留讀值、樣本時間和故障，不會把 `None` 或舊樣本改成正常值。
- `config.py` 定義 `ControlConfig`。感測範圍、時間界線與脈波上限均須明確提供；real 模式還必須設 `calibration_confirmed=true` 才能啟動控制。未校正的實物數值不得從測試設定推定。
- `state_machine.py` 定義 `Controller.step()`，只將 `ControlInput` 轉為 `ControlDecision`，不操作資料庫、GPIO、相機或執行緒。狀態包含 `SAFE_OFF`、`IDLE`、`ARMING`、`DISPENSING`、`COOLDOWN`、`FAULT`。
- `ports.py` 定義 `HardwarePort` 及獨立的 `WakeSignalPort`。PIR 只提供喚醒辨識的訊號，不屬於控制安全快照，也不授權啟泵。
- `mock_hardware.py` 提供 `VirtualClock` 與 `MockHardware`，可重播感測輸入、PIR 喚醒、泵命令、監督脈波和 LCD 更新；支援未知讀值、感測器中斷、讀取例外、虛擬延遲與脈波倒退。虛擬延遲只推進模擬時鐘、不等待真實時間，樣本時間戳維持原值。

Mock 的預設泵狀態為關閉；泵命令與監督脈波分別記錄。Mock 測試不載入 `gpiozero`／`lgpio`，也不操作 Raspberry Pi GPIO。真機後端、實際感測器、馬達驅動與 LCD 仍待 Phase 6，不能以 Mock 測試宣稱硬體停泵已驗收。

狀態機只在 `safety_ready`、感測值有效、單人身分租約仍有效、杯位穩定且水位未到停水線時進入 `ARMING`；`session_ready` 尚未成立時保持泵關。若資料庫已建立 session（`session_ready=True`）但啟泵前條件失效，控制器會回傳一次終止原因，讓服務結算該事件。`DISPENSING` 固定啟動時的 `user_id`；杯子移開或水位到線進入 `COOLDOWN`，異常、逾時、流量上限或緊急停泵會進入需人工重設的 `FAULT`。冷卻後須確認杯子移開才回 `IDLE`。只有出水中的流量計累計值倒退會鎖定流量故障；人工重設時可在安全輸入正常、杯子移開後重新建立脈波基準。

`level_cm` 表示感測器至水面的距離，因此程式以 `level_cm <= level_stop_cm` 判定到達停水線。方向、有效距離、流量脈波及時間界線都必須由實物校正；目前範例故意沒有實測值。複製 `config/device.example.toml` 為本機 `config/device.toml` 後才能填寫；後者會被 Git 忽略。日後 Real Pump 仍須檢查 `ready_for_real_hardware` 並使用獨立硬體停泵保護。

控制測試：

```bash
.venv/bin/python -m unittest discover -s tests/control -v
```

完整測試：

```bash
.venv/bin/python -m unittest discover -s tests -v
```

模擬控制服務與資料庫事件串接仍待 P3-T03。安全流程與下一步見 [模擬控制計畫](../../docs/superpowers/plans/2026-11-21-03-simulated-control.md) 與 [硬體控制計畫](../../docs/superpowers/plans/2026-11-21-06-hardware.md)。

GPIO 腳位與安全距離仍須依實物確認，見 [硬體驗證](../../docs/hardware.md)。
