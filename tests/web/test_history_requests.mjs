import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const appSource = readFileSync(new URL("../../web/static/app.js", import.meta.url), "utf8");

class FakeElement {
  constructor(tagName = "element") {
    this.tagName = tagName;
    this.dataset = {};
    this.className = "";
    this.classList = { toggle() {} };
    this.children = [];
    this.listeners = {};
    this.hidden = false;
    this.disabled = false;
    this.textContent = "";
  }

  addEventListener(type, listener) {
    this.listeners[type] = listener;
  }

  append(...children) {
    this.children.push(...children);
  }

  replaceChildren(...children) {
    this.children = [...children];
  }
}

function response(items) {
  return {
    ok: true,
    status: 200,
    json: async () => ({ items })
  };
}

function makeHarness() {
  const requests = [];
  let timerId = 0;
  const elements = new Map();
  for (const selector of [
    "#page-message",
    "#device-state",
    "#device-updated",
    "#device-fault",
    "#history-message",
    "#load-more",
    "#admin-records"
  ]) {
    elements.set(selector, new FakeElement());
  }

  const form = new FakeElement("form");
  form.elements = {
    start: { value: "" },
    end: { value: "" },
    user_id: { value: "1" }
  };
  elements.set("#history-filter", form);

  const document = {
    body: { dataset: { page: "admin", statusPollMs: "1000" } },
    hidden: false,
    querySelector(selector) {
      if (selector === "[data-logout]") return null;
      return elements.get(selector) ?? null;
    },
    createElement(tagName) {
      return new FakeElement(tagName);
    },
    addEventListener() {}
  };
  const window = {
    setTimeout() {
      timerId += 1;
      return timerId;
    },
    clearTimeout() {},
    location: { assign() {} }
  };
  const fetch = (path, options) => {
    if (path === "/api/device/status") {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ is_online: false })
      });
    }

    let resolve;
    const pending = new Promise((done) => {
      resolve = done;
    });
    requests.push({ path, options, resolve });
    // Deliberately ignore AbortSignal so the test proves stale responses are
    // harmless even when a transport cannot cancel work already in flight.
    return pending;
  };

  vm.runInNewContext(appSource, {
    AbortController,
    Date,
    Intl,
    Number,
    Object,
    Promise,
    String,
    URLSearchParams,
    document,
    fetch,
    window
  });
  return { elements, form, requests };
}

async function flushAsyncWork() {
  await Promise.resolve();
  await Promise.resolve();
  await new Promise((resolve) => setImmediate(resolve));
}

function record(userId, index) {
  return {
    user_id: userId,
    ended_at_utc: "2026-11-22T04:15:00Z",
    volume_ml: 100 + index,
    status: "completed",
    stop_reason: "level_reached"
  };
}

test("a late response from an earlier filter cannot replace the current results", async () => {
  const { elements, form, requests } = makeHarness();
  assert.equal(requests.length, 1);
  assert.match(requests[0].path, /user_id=1/);

  form.elements.user_id.value = "2";
  form.listeners.submit({ preventDefault() {} });
  assert.equal(requests.length, 2);
  assert.match(requests[1].path, /user_id=2/);

  requests[1].resolve(response([record(2, 1)]));
  await flushAsyncWork();
  requests[0].resolve(response([record(1, 1)]));
  await flushAsyncWork();

  const displayedUserIds = elements
    .get("#admin-records")
    .children
    .filter((row) => row.tagName === "tr" && row.children.length > 1)
    .map((row) => row.children[0].textContent);
  assert.deepEqual(displayedUserIds, ["2"]);
});

test("load-more ignores duplicate clicks and advances from the accepted page", async () => {
  const { elements, requests } = makeHarness();
  requests[0].resolve(response(Array.from({ length: 50 }, (_, i) => record(1, i))));
  await flushAsyncWork();

  const loadMore = elements.get("#load-more");
  assert.equal(loadMore.hidden, false);
  loadMore.listeners.click();
  loadMore.listeners.click();

  assert.equal(requests.length, 2, "only one offset=50 request should be active");
  assert.match(requests[1].path, /offset=50/);

  requests[1].resolve(response(Array.from({ length: 50 }, (_, i) => record(1, i + 50))));
  await flushAsyncWork();
  loadMore.listeners.click();

  assert.equal(requests.length, 3);
  assert.match(requests[2].path, /offset=100/);
  requests[2].resolve(response([]));
  await flushAsyncWork();
});
