# Pi 同 Wi-Fi 鏡頭登入部署

此設定以目前 Pi `172.20.10.14` 為例。手機／電腦使用 `https://172.20.10.14/login`；位址變動時先修改 `Caddyfile` 再重新載入 Caddy。網站與 Python 辨識工作程式均只監聽 Pi 本機 loopback；只有 Caddy 的 443 埠對同網路裝置開放。

## Pi 上的檔案與服務

- 網站：`/home/user/workspace/aiot-web/{frontend,backend}`；保留 `backend/.env`、`backend/data/` 與使用者資料。
- 辨識：`/home/user/workspace/aiot-recognition/face_login_worker.py`，沿用該目錄的 `models/`、`data/faces_sface.sqlite3`；臉部庫只讀。
- `aiot-face-login.service`：Python HTTP 僅綁 `127.0.0.1:8765`，不開啟 Pi USB/CSI 相機。
- `aiot-web.service`：Node 服務僅綁 `127.0.0.1:3001`，`NODE_ENV=production`、`SECURE_COOKIES=true`。
- Debian Caddy：`/etc/caddy/Caddyfile`；`tls internal` 在本地簽發 HTTPS 憑證並反向代理 Node。

部署前備份 `backend/data/water_app.sqlite3`，以唯讀方式核對 Pi 人臉庫 ID `1/3/7` 及網站帳號綁定；網站啟動時會將舊的 `cychen=2` 修正為 7，不改密碼、身體資料或飲水紀錄的 `user_id`。部署程式時不要覆蓋 `.env`、`backend/data/`、辨識 `models/` 和私人 `data/`。

安裝與啟用後，檢查：

```bash
sudo systemctl status aiot-face-login aiot-web caddy --no-pager
curl -fsS http://127.0.0.1:8765/health
curl -fsS http://127.0.0.1:3001/api/health
curl -fsS --cacert /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt \
  https://172.20.10.14/api/health
ss -lnt
```

`ss` 應顯示 8765 與 3001 僅綁 `127.0.0.1`，443 對區網開放。HTTPS 的登入 Cookie 應有 `Secure; HttpOnly; SameSite=Lax`。

## 手機／電腦首次使用

從 Pi 取出 **CA 公開根憑證**（上列 `root.crt`，不是同目錄的私鑰），核對 SHA-256 指紋後安裝並設為信任。每支要使用鏡頭登入的裝置都需做一次。CA 私鑰永遠留在 Pi；不要放入 Git 或以公開網頁提供。完成後在同 Wi-Fi 開啟 `https://172.20.10.14/login`，瀏覽器網址列應沒有憑證警告，再點「開啟鏡頭辨識登入」並允許鏡頭。若 Pi IP 改變，更新 Caddy 位址與使用網址。

本功能沒有可靠活體檢測，照片或其他螢幕可能冒用身分，定位為展示／便利登入；仍可改用帳密登入。手機鏡頭實測、三位本人辨識、陌生人／多人拒絕及跨裝置隔離需在實際裝置上驗收。
