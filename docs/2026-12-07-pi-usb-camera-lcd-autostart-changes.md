# 2026-12-07 Pi USB Cam、LCD 與開機服務修改紀錄

## 問題與定位

Pi 5 重新接上 SPI LCD 後開機全白。SSH 檢查到 `fb_st7789v` framebuffer 已載入、尺寸 240×320／16 bpp，卻沒有辨識或 LCD 程序在執行。寫入反相面板對應的黑色資料後，使用者確認 LCD 變黑；呼叫既有 `LcdDisplay.show_standby()` 後，使用者確認白底水滴待機圖完整顯示，右下白塊消失。因此白屏的直接原因是重開機後沒有人寫入畫面，硬體通訊已由實體顯示驗證。

Pi 上的 USB Cam 是 `USB2.0 PC CAMERA`，影像節點 `/dev/video0`，固定裝置別名 `/dev/v4l/by-id/usb-Generic_USB2.0_PC_CAMERA-video-index0`；OpenCV 已成功讀得 640×480 影格。

## 程式與服務

- 沿用 `live_recognize.py` 的 YuNet／SFace、PIR GPIO27、五秒交接與 LCD 狀態機。`--lcd` 現可搭配 OpenCV 的 USB Cam；`--camera-device` 選固定裝置路徑，避免 `/dev/video0` 編號漂移。
- USB Cam 可選順時針旋轉與水平鏡像；方向處理在偵測前執行，影像、人臉框與文字共用座標。Pi Cam 舊方向校正與 LCD 面板的 180°／RGB565 處理不變。
- USB 橫向 4:3 影像依比例縮至直向 LCD 中央；上下黑邊保留完整視野。使用者選擇這種顯示方式，並已確認 `--usb-mirror` 的左右方向正確。程式沒有數位放大或裁切。
- 新增 `systemd/aiot-recognition.service`，設計為開機以 `user` 身分啟動：PIR 待機圖 → 偵測移動後開 USB Cam → 同一位已註冊者穩定辨識五秒後釋放相機，顯示 `Waiting for water stop` → `SIGUSR1` 模擬出水結束並恢復待機。錯誤由 journal 記錄，服務重試有頻率限制。

## 驗證與未完成條件

本機 46 個聚焦測試通過，`compileall` 與 `git diff --check` 通過。Pi 上已以固定 USB 裝置路徑讀得 640×480 影格，使用者在 LCD 上看到即時影像、人臉框與姓名，並於 2026-12-08 確認左右方向正確。純色帶及中灰／暖膚色／淺米色的實體 LCD 顯色正常；原始 USB 影格本身偏暗、低彩度，交換紅藍通道使畫面更藍，提亮增色的試驗沒有明顯改善，兩者均已撤回。再次即時預覽時使用者表示顏色比較正常；現場照明及鏡頭距離仍影響觀看效果。

服務檔已安裝到 `/etc/systemd/system/aiot-recognition.service`，Pi 上 `systemd-analyze verify` 通過，目前 `disabled`／`inactive`。開機自啟尚未完成：PIR OUT 對 GND 的最高電壓尚未量測，且先前 GPIO27 持續高電位，無人時回低電位也尚未確認。使用者目前沒有三用電表；已告知先關機斷開 PIR OUT 與 GPIO27。完成電壓與待機訊號驗證後，才執行 `sudo systemctl enable --now aiot-recognition.service`，再實際測試重開機待機、喚醒、辨識交接及 `SIGUSR1` 恢復。出水控制、繼電器、水流量感測器仍未接入；本次不會啟動水泵。

詳細指令見 [辨識工具操作說明](../raspberry_pi/recognition/README.md)。
