# Mobile Face Login Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a phone or computer on the Pi LAN open its front camera, send frames to Pi for YuNet/SFace recognition, and log the recognized account into that same browser.

**Architecture:** Caddy supplies trusted local HTTPS and proxies to Express on loopback. Express owns a per-browser, expiring scan attempt and sends bounded JPEG frames to a loopback Python recognizer, which loads the existing models and face DB read-only. Success from two consecutive frames sets the existing session Cookie in the responding browser.

**Tech Stack:** React/Vite, Express 5, Node 24, Python 3/OpenCV/SQLite, Caddy on Raspberry Pi.

**Spec:** `docs/superpowers/specs/2026-12-08-mobile-face-login-design.md`

## Global Constraints

- Face IDs: Raiden 1 → `rytsai`; Maoz 3 → `jmtsai`; Chris 7 → `cychen`.
- Keep biometric DB read-only and no uploaded frames on disk.
- Reject zero/multiple/unknown faces; SFace threshold 0.50, runner-up margin 0.05; two consecutive matching frames to log in.
- Replace globally claimable `face-status` / `face-login`; keep password login.
- Same Wi-Fi only; trusted local HTTPS on the client; Node and recognition service loopback only.
- Keep unrelated dirty Raspberry Pi recognition files intact. No git staging/commit/push.

## Review Focus

- Two phones scanning simultaneously must never exchange identities: backend concurrency test.
- Client can send a claimed person ID or random JPEG: server ignores identity claims and rejects invalid data: backend tests.
- Unknown, multiple faces, or identity changes reset the streak: recognizer + backend tests.
- Scan cancellation and navigation release the browser camera: frontend test.
- Caddy trust or Python service failure gives a clear fallback to password login: deployment/browser checks.

---

### Task 1: Repair identity mapping and retire global handoff

**Files:** Modify `backend/src/db/seed-data.js`, `backend/src/routes/auth.js`, `frontend/src/pages/login-page.jsx`, `frontend/src/lib/api.js`, `frontend/src/components/auth/auth-provider.jsx`; test `backend/tests/face-handoff.test.js`, `backend/tests/db-and-seed.test.js`, `frontend/src/__tests__/auth-and-profile.test.jsx`; update relevant docs.

**Interfaces:** `cychen.face_person_id=7`; old unauthenticated global face status/login no longer available.

- [ ] Change mapping expectation in tests and add a migration/reconciliation test for an existing `cychen=2` row.
- [ ] Run focused tests and confirm failure.
- [ ] Add idempotent mapping reconciliation without overwriting member profile/passwords; disable old globally claimable browser handoff routes and UI.
- [ ] Run focused tests and confirm pass; verify three unique mappings and preserved water record user IDs.

### Task 2: Pi frame recognizer

**Files:** Create `raspberry_pi/recognition/face_login_worker.py`; test `tests/test_face_login_worker.py`.

**Interfaces:** loopback HTTP `POST /recognize` with JPEG bytes; JSON `{person_id: integer|null, reason: string}`; `GET /health`. Load `face_photo_utils.load_models`, `face_store.load_registered_people`, and `live_recognize.match_person_feature` once at start; `people.id` only.

- [ ] Write tests for one known face feature, no/multiple face, unknown, malformed/oversized frame, and health/startup failure.
- [ ] Run worker tests and confirm failure.
- [ ] Implement serialized inference, frame byte/pixel limits, read-only DB, and loopback binding; never open Pi camera or save images.
- [ ] Run tests, syntax checks, and manual loopback health check.

### Task 3: Browser-bound scan API

**Files:** Create `backend/src/services/face-login-service.js`, `backend/src/routes/face-scan.js`; modify `backend/src/app.js`, `backend/src/config.js`, `backend/src/middleware/auth.js`; test `backend/tests/face-scan.test.js`.

**Interfaces:** `POST /api/auth/face-scan/start` returns expiring attempt; `POST /api/auth/face-scan/frame` accepts raw `image/jpeg` and returns `{status:'scanning'|'authenticated', user?}`; `POST /api/auth/face-scan/cancel` invalidates attempt. Random per-browser HttpOnly attempt cookie; same-origin check; 30-second attempt; two consecutive matching frames; bounded upload and request rate; Python URL loopback configurable.

- [ ] Write tests for success/standard session Cookie, mismatched browser/attempt, no/multiple/unknown/identity change, expired/cancelled attempts, bad MIME/size, worker failure and concurrency.
- [ ] Run focused backend tests and confirm failure.
- [ ] Implement scan state and bounded worker HTTP call; never accept identity from client or expose names before authentication.
- [ ] Run focused backend tests and confirm pass; existing auth/health tests remain green.

### Task 4: Camera login UI

**Files:** Create `frontend/src/components/auth/face-camera-login.jsx`; modify `frontend/src/pages/login-page.jsx`, `frontend/src/lib/api.js`, `frontend/src/components/auth/auth-provider.jsx`; test `frontend/src/__tests__/auth-and-profile.test.jsx`.

**Interfaces:** User clicks Start, `getUserMedia({video:{facingMode:'user'},audio:false})`, preview, JPEG ~640px about once/second, one request in flight; success updates AuthProvider and navigates to dashboard; Stop/unmount/timeout stop all tracks.

- [ ] Write UI tests for start, permission/HTTPS error, upload success, cancel, unmount camera cleanup.
- [ ] Run focused frontend tests and confirm failure.
- [ ] Implement clear preview, progress, errors, password fallback, and bounded frame loop.
- [ ] Run frontend tests and production build.

### Task 5: Pi HTTPS and deployment

**Files:** Create `deploy/pi/Caddyfile`, `deploy/pi/aiot-web.service`, `deploy/pi/aiot-face-login.service`; update `README.md`, `backend/README.md`, `frontend/README.md`, `docs/api-contract.md`.

**Interfaces:** Caddy local CA serves HTTPS on Pi LAN IP; Node binds `127.0.0.1:3001`; Python binds `127.0.0.1` only; service restart on boot. Phone must trust public CA root.

- [ ] Read-only verify Pi's current services, model/DB IDs, account bindings, and runtime paths; back up app DB.
- [ ] Add configs and docs; validate Caddy/systemd syntax where tools are installed; deploy app and worker without touching unrelated Pi recognition service.
- [ ] Verify loopback worker, HTTPS health/page, HTTP 3001 inaccessible from LAN, no global handoff login, and `Secure` session Cookie.
- [ ] Verify camera permission and one-face/unknown/multiple-face behavior on actual phone/computer; if physical client unavailable, report exact pending acceptance and do not claim it passed.
