(() => {
  "use strict";

  const page = document.body.dataset.page;
  if (page !== "dashboard" && page !== "admin") return;

  const pageMessage = document.querySelector("#page-message");
  const deviceBadge = document.querySelector("#device-state");
  const deviceUpdated = document.querySelector("#device-updated");
  const deviceFault = document.querySelector("#device-fault");
  const configuredPollMs = Number(document.body.dataset.statusPollMs);
  const pollIntervalMs = Number.isFinite(configuredPollMs)
    && configuredPollMs >= 1000
    && configuredPollMs <= 60000
    ? configuredPollMs
    : 1000;
  const pageSize = 50;

  let statusTimer = null;
  let statusController = null;
  let statusRequestPending = false;
  let historyOffset = 0;
  let historyQuery = null;
  let historyGeneration = 0;
  let historyRequestController = null;
  let historyRequestPending = false;

  function showMessage(node, text, isError = false) {
    if (!node) return;
    node.textContent = text;
    node.classList.toggle("is-error", isError);
  }

  function todayInTaipei() {
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone: "Asia/Taipei",
      year: "numeric",
      month: "2-digit",
      day: "2-digit"
    }).formatToParts(new Date());
    const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
    return `${values.year}-${values.month}-${values.day}`;
  }

  function shiftDay(day, offset) {
    const [year, month, date] = day.split("-").map(Number);
    const shifted = new Date(Date.UTC(year, month - 1, date + offset));
    return shifted.toISOString().slice(0, 10);
  }

  function formattedVolume(value) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
    return new Intl.NumberFormat("zh-TW", { maximumFractionDigits: 1 }).format(Number(value));
  }

  function taipeiDateTime(value) {
    if (!value) return "時間未知";
    const normalized = value.replace(/\.(\d{3})\d+(?=Z$)/, ".$1");
    const date = new Date(normalized);
    if (Number.isNaN(date.getTime())) return "時間未知";
    return new Intl.DateTimeFormat("zh-TW", {
      timeZone: "Asia/Taipei",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23"
    }).format(date);
  }

  async function fetchJson(path, options = {}) {
    const response = await fetch(path, {
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json", ...(options.headers || {}) },
      ...options
    });
    if (response.status === 401) {
      window.location.assign("/login");
      throw new Error("登入已失效");
    }
    if (!response.ok) throw new Error(`服務回應 ${response.status}`);
    return response.json();
  }

  function setDeviceOffline(message) {
    if (deviceBadge) {
      deviceBadge.dataset.deviceState = "offline";
      deviceBadge.textContent = "離線";
    }
    if (deviceUpdated) deviceUpdated.textContent = message || "目前無法取得設備狀態";
    if (deviceFault) {
      deviceFault.textContent = "";
      deviceFault.hidden = true;
    }
  }

  function updateDeviceStatus(status) {
    if (!status || status.is_online !== true) {
      setDeviceOffline("目前無法取得設備狀態");
      return;
    }

    const labels = {
      safe_off: "安全待機",
      idle: "待機中",
      arming: "準備出水",
      dispensing: "控制程序回報出水中",
      cooldown: "停止後冷卻",
      fault: "故障鎖定"
    };
    if (!labels[status.state]) {
      setDeviceOffline("設備狀態無效");
      return;
    }

    deviceBadge.dataset.deviceState = status.state;
    deviceBadge.textContent = labels[status.state];
    deviceUpdated.textContent = status.updated_at_utc
      ? `最後更新：${taipeiDateTime(status.updated_at_utc)}`
      : "已連線，尚無更新時間";
    if (deviceFault) {
      deviceFault.textContent = status.fault_code ? `故障代碼：${status.fault_code}` : "";
      deviceFault.hidden = !status.fault_code;
    }
  }

  async function pollDeviceStatus() {
    if (document.hidden || statusRequestPending) return;
    statusRequestPending = true;
    statusController = new AbortController();
    const timeout = window.setTimeout(() => statusController?.abort(), 4000);
    try {
      const status = await fetchJson("/api/device/status", {
        signal: statusController.signal
      });
      updateDeviceStatus(status);
    } catch (error) {
      setDeviceOffline(error.name === "AbortError" ? "設備狀態讀取逾時" : "設備狀態暫時無法取得");
    } finally {
      window.clearTimeout(timeout);
      statusController = null;
      statusRequestPending = false;
      if (!document.hidden) statusTimer = window.setTimeout(pollDeviceStatus, pollIntervalMs);
    }
  }

  function statusLabel(status) {
    return ({
      completed: "已完成",
      interrupted: "中斷",
      failed: "異常",
      running: "處理中"
    })[status] || "未知";
  }

  function stopReasonLabel(reason) {
    return ({
      level_reached: "到達水位",
      cup_removed: "杯子移開",
      sensor_fault: "感測器異常",
      flow_sensor_fault: "流量感測器異常",
      no_flow: "未偵測到流量",
      flow_limit: "流量超過上限",
      timeout: "逾時",
      emergency_stop: "緊急停止",
      shutdown: "設備關閉",
      restart: "設備重新啟動",
      database_error: "資料儲存異常"
    })[reason] || (reason ? String(reason) : "—");
  }

  function addCell(row, value, className = "") {
    const cell = document.createElement("td");
    if (className) cell.className = className;
    cell.textContent = value;
    row.append(cell);
  }

  function addEmptyRow(body, columnCount, message) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.className = "empty-cell";
    cell.colSpan = columnCount;
    cell.textContent = message;
    row.append(cell);
    body.replaceChildren(row);
  }

  function recordRow(record) {
    const row = document.createElement("tr");
    if (page === "admin") addCell(row, String(record.user_id), "numeric");
    addCell(row, taipeiDateTime(record.ended_at_utc));
    addCell(row, record.volume_ml === null ? "未知" : `${formattedVolume(record.volume_ml)} mL`, "numeric");
    addCell(row, statusLabel(record.status));
    addCell(row, stopReasonLabel(record.stop_reason));
    return row;
  }

  function historyBody() {
    return document.querySelector(page === "admin" ? "#admin-records" : "#personal-records");
  }

  async function loadRecords({ append = false } = {}) {
    const body = historyBody();
    const message = document.querySelector("#history-message");
    const loadMore = document.querySelector("#load-more");
    const form = document.querySelector("#history-filter");
    if (!body || !form) return;

    if (!append) {
      historyGeneration += 1;
      historyRequestController?.abort();
      historyRequestController = null;
      historyRequestPending = false;
      historyOffset = 0;
      body.replaceChildren();
      historyQuery = new URLSearchParams({
        start: form.elements.start.value,
        end: form.elements.end.value,
        limit: String(pageSize),
        offset: "0"
      });
      if (page === "admin" && form.elements.user_id.value) {
        historyQuery.set("user_id", form.elements.user_id.value);
      }
      if (loadMore) loadMore.hidden = true;
    }
    if (!historyQuery || (append && historyRequestPending)) return;

    const requestGeneration = historyGeneration;
    const query = new URLSearchParams(historyQuery);
    query.set("offset", String(historyOffset));
    const route = page === "admin" ? "/api/admin/dispenses" : "/api/me/dispenses";
    const requestController = new AbortController();
    historyRequestController = requestController;
    historyRequestPending = true;
    if (loadMore) loadMore.disabled = true;
    showMessage(message, append ? "載入更多紀錄中" : "載入取水紀錄中");

    try {
      const result = await fetchJson(`${route}?${query.toString()}`, {
        signal: requestController.signal
      });
      if (requestGeneration !== historyGeneration) return;
      if (!append) body.replaceChildren();
      if (result.items.length === 0 && historyOffset === 0) {
        addEmptyRow(body, page === "admin" ? 5 : 4, "這段日期沒有取水紀錄");
      } else {
        result.items.forEach((record) => body.append(recordRow(record)));
      }
      historyOffset += result.items.length;
      if (loadMore) loadMore.hidden = result.items.length < pageSize;
      showMessage(message, result.items.length === 0 && historyOffset === 0 ? "目前沒有符合條件的紀錄" : "");
    } catch (error) {
      if (requestGeneration !== historyGeneration) return;
      body.replaceChildren();
      if (loadMore) loadMore.hidden = true;
      addEmptyRow(body, page === "admin" ? 5 : 4, "紀錄暫時無法載入");
      showMessage(message, "紀錄暫時無法載入，請稍後重試。", true);
      if (pageMessage && error.message === "登入已失效") {
        showMessage(pageMessage, "登入已失效，正在返回登入頁。", true);
      }
    } finally {
      if (requestGeneration === historyGeneration && historyRequestController === requestController) {
        historyRequestController = null;
        historyRequestPending = false;
        if (loadMore) loadMore.disabled = false;
      }
    }
  }

  function displaySummary(summary) {
    const volume = document.querySelector("#today-volume");
    const count = document.querySelector("#today-count");
    const day = document.querySelector("#summary-day");
    if (volume) volume.textContent = formattedVolume(summary.volume_ml);
    if (count) count.textContent = new Intl.NumberFormat("zh-TW").format(summary.count);
    if (day) day.textContent = `${summary.day}（台灣日期）`;
  }

  async function loadSummary() {
    try {
      const query = new URLSearchParams({ day: todayInTaipei() });
      displaySummary(await fetchJson(`/api/me/summary?${query.toString()}`));
    } catch (error) {
      const volume = document.querySelector("#today-volume");
      const count = document.querySelector("#today-count");
      const day = document.querySelector("#summary-day");
      if (volume) volume.textContent = "—";
      if (count) count.textContent = "—";
      if (day) day.textContent = "統計暫時無法取得";
      if (pageMessage && error.message !== "登入已失效") {
        showMessage(pageMessage, "今日統計暫時無法載入。", true);
      }
    }
  }

  function initializeHistory() {
    const form = document.querySelector("#history-filter");
    if (!form) return;
    const today = todayInTaipei();
    form.elements.start.value = shiftDay(today, -29);
    form.elements.end.value = today;
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      loadRecords();
    });
    document.querySelector("#load-more")?.addEventListener("click", () => loadRecords({ append: true }));
    loadRecords();
  }

  document.querySelector("[data-logout]")?.addEventListener("click", async () => {
    try {
      const response = await fetch("/logout", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" }
      });
      if (response.ok) window.location.assign("/login");
      else showMessage(pageMessage, "登出失敗，請重新整理後再試。", true);
    } catch (_) {
      showMessage(pageMessage, "無法連線到登出服務。", true);
    }
  });

  initializeHistory();
  if (page === "dashboard") loadSummary();
  pollDeviceStatus();

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      window.clearTimeout(statusTimer);
      statusController?.abort();
    } else {
      window.clearTimeout(statusTimer);
      pollDeviceStatus();
    }
  });
})();
