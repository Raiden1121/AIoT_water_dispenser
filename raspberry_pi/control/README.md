# 出水控制模組

本目錄提供與 GPIO 分離的控制資料型別、硬體 Protocol 和可重播 Mock。`HardwarePort` 描述感測快照讀取、馬達開關命令、獨立監督脈波及 LCD 更新；這些介面不代表實體 GPIO 或安全監督電路已實作。

- `models.py` 定義不可變的 `SensorSnapshot`、身分／控制輸入與輸出、控制狀態及 `DisplayState`。快照保留讀值、樣本時間和故障，不會把 `None` 或舊樣本改成正常值。
- `ports.py` 定義 `HardwarePort` 及獨立的 `WakeSignalPort`。PIR 只提供喚醒辨識的訊號，不屬於控制安全快照，也不授權啟泵。
- `mock_hardware.py` 提供 `VirtualClock` 與 `MockHardware`，可重播感測輸入、PIR 喚醒、泵命令、監督脈波和 LCD 更新；支援未知讀值、感測器中斷、讀取例外、虛擬延遲與脈波倒退。虛擬延遲只推進模擬時鐘、不等待真實時間，樣本時間戳維持原值。

Mock 的預設泵狀態為關閉；泵命令與監督脈波分別記錄。Mock 測試不載入 `gpiozero`／`lgpio`，也不操作 Raspberry Pi GPIO。真機後端、實際感測器、馬達驅動與 LCD 仍待 Phase 6，不能以 Mock 測試宣稱硬體停泵已驗收。

控制測試：

```bash
.venv/bin/python -m unittest discover -s tests/control -v
```

完整測試：

```bash
.venv/bin/python -m unittest discover -s tests -v
```

控制狀態機與整合服務尚待 P3-T02／P3-T03。安全流程與下一步見 [模擬控制計畫](../../docs/superpowers/plans/2026-11-21-03-simulated-control.md) 與 [硬體控制計畫](../../docs/superpowers/plans/2026-11-21-06-hardware.md)。

GPIO 腳位與安全距離仍須依實物確認，見 [硬體驗證](../../docs/hardware.md)。
