"""Durable, pump-independent upload of completed water measurements."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import sqlite3
from threading import Event, Thread
import time
import tomllib
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


@dataclass(frozen=True, slots=True)
class WaterReportConfig:
    mode: str
    api_url: str | None = None
    token_file: Path | None = None
    outbox_path: Path | None = None

    @classmethod
    def from_toml(cls, path: str | Path) -> WaterReportConfig:
        with Path(path).open("rb") as file:
            data = tomllib.load(file)
        report = data.get("water_report")
        if not isinstance(report, dict) or report.get("mode") not in ("normal", "off"):
            raise ValueError("[water_report] mode 必須為 normal 或 off")
        if report["mode"] == "off":
            return cls(mode="off")
        url = report.get("api_url")
        token_file = report.get("token_file")
        outbox_path = report.get("outbox_path")
        parsed = urlparse(url) if isinstance(url, str) else None
        if (
            parsed is None or parsed.scheme != "http"
            or parsed.hostname not in ("127.0.0.1", "localhost")
            or parsed.path != "/api/water-records"
            or not isinstance(token_file, str) or not token_file
            or not isinstance(outbox_path, str) or not outbox_path
        ):
            raise ValueError("一般取水上傳須設定 loopback API、token_file 與 outbox_path")
        return cls("normal", url, Path(token_file), Path(outbox_path))


@dataclass(slots=True)
class FlowRecordSession:
    session_id: str
    face_person_id: int
    start_pulses: int
    measurement_status: str
    last_pulses: int = field(init=False)
    started_at: str | None = field(default=None, init=False)
    ended_at: str | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        if not self.session_id or self.face_person_id <= 0 or self.start_pulses < 0:
            raise ValueError("取水 session 識別或脈波基準無效")
        if self.measurement_status not in ("estimated", "confirmed"):
            raise ValueError("量測狀態無效")
        self.last_pulses = self.start_pulses

    def observe(self, total_pulses: int, observed_at_utc: str) -> bool:
        if isinstance(total_pulses, bool) or not isinstance(total_pulses, int) or total_pulses < self.last_pulses:
            raise ValueError("取水脈波讀值無效或倒退")
        if total_pulses == self.last_pulses:
            return False
        if self.started_at is None:
            self.started_at = observed_at_utc
        self.ended_at = observed_at_utc
        self.last_pulses = total_pulses
        return True

    def finish(self, volume_ml: float, stop_reason: str) -> dict | None:
        if self.started_at is None or self.ended_at is None:
            return None
        if not isinstance(volume_ml, (int, float)) or not math.isfinite(volume_ml) or volume_ml <= 0:
            raise ValueError("本次裝水量無效")
        return {
            "session_id": self.session_id,
            "face_person_id": self.face_person_id,
            "volume_ml": round(volume_ml, 1),
            "pulses": self.last_pulses - self.start_pulses,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "stop_reason": stop_reason,
            "measurement_status": self.measurement_status,
        }


def _post_water_record(url: str, token: str, payload: dict) -> int:
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Device-Token": token},
        method="POST",
    )
    try:
        with urlopen(request, timeout=3) as response:
            return response.status
    except HTTPError as exc:
        return exc.code


class WaterRecordReporter:
    """Store a fixed payload before upload, then retry without touching GPIO."""

    def __init__(
        self,
        outbox_path: str | Path,
        api_url: str,
        token: str,
        *,
        post_func: Callable[[str, str, dict], int] = _post_water_record,
        now_fn: Callable[[], float] = time.time,
    ) -> None:
        if not token:
            raise ValueError("裝置 token 不可為空")
        self.path = Path(outbox_path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.api_url = api_url
        self._token = token
        self._post = post_func
        self._now = now_fn
        self._stop = Event()
        self._thread: Thread | None = None
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS reports (
                    session_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_attempt_at REAL NOT NULL DEFAULT 0,
                    last_error TEXT
                );
                CREATE TABLE IF NOT EXISTS active_sessions (
                    session_id TEXT PRIMARY KEY
                );
            """)
        os.chmod(self.path, 0o600)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=3)
        connection.row_factory = sqlite3.Row
        return connection

    def enqueue(self, payload: dict) -> None:
        session_id = payload.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id 不可為空")
        serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        with self._connect() as db:
            existing = db.execute(
                "SELECT payload_json FROM reports WHERE session_id = ?", (session_id,)
            ).fetchone()
            if existing is not None:
                if existing["payload_json"] != serialized:
                    raise ValueError("同一 session_id 的上傳內容不可變更")
                return
            db.execute(
                "INSERT INTO reports (session_id, payload_json) VALUES (?, ?)",
                (session_id, serialized),
            )

    def pending_count(self) -> int:
        with self._connect() as db:
            return db.execute("SELECT COUNT(*) FROM reports WHERE state = 'pending'").fetchone()[0]

    def status(self, session_id: str) -> str | None:
        with self._connect() as db:
            row = db.execute("SELECT state FROM reports WHERE session_id = ?", (session_id,)).fetchone()
            return row["state"] if row is not None else None

    def mark_active(self, session_id: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR IGNORE INTO active_sessions VALUES (?)", (session_id,))

    def clear_active(self, session_id: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM active_sessions WHERE session_id = ?", (session_id,))

    def recover_interrupted(self) -> list[str]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT a.session_id FROM active_sessions a "
                "LEFT JOIN reports r ON r.session_id = a.session_id "
                "WHERE r.session_id IS NULL ORDER BY a.session_id"
            ).fetchall()
            db.execute("DELETE FROM active_sessions")
            return [row["session_id"] for row in rows]

    def run_once(self) -> tuple[str, str] | None:
        now = self._now()
        with self._connect() as db:
            row = db.execute(
                "SELECT session_id, payload_json, attempts FROM reports "
                "WHERE state = 'pending' AND next_attempt_at <= ? "
                "ORDER BY rowid LIMIT 1",
                (now,),
            ).fetchone()
        if row is None:
            return None
        session_id = row["session_id"]
        try:
            status = self._post(self.api_url, self._token, json.loads(row["payload_json"]))
        except (OSError, TimeoutError):
            status = 503
        if status in (200, 201):
            state = "delivered"
            with self._connect() as db:
                db.execute("UPDATE reports SET state = ?, last_error = NULL WHERE session_id = ?", (state, session_id))
        elif 400 <= status < 500:
            state = "rejected"
            with self._connect() as db:
                db.execute(
                    "UPDATE reports SET state = ?, last_error = ? WHERE session_id = ?",
                    (state, f"HTTP {status}", session_id),
                )
        else:
            state = "retry"
            attempts = row["attempts"] + 1
            delay = min(300, 2 ** min(attempts, 8))
            with self._connect() as db:
                db.execute(
                    "UPDATE reports SET attempts = ?, next_attempt_at = ?, last_error = ? "
                    "WHERE session_id = ?",
                    (attempts, now + delay, f"HTTP {status}", session_id),
                )
        return session_id, state

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = Thread(target=self._run, name="water-record-upload", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                result = self.run_once()
                if result is not None:
                    session_id, state = result
                    print(f"[取水上傳] session_id={session_id} {state}", flush=True)
            except (sqlite3.Error, ValueError) as exc:
                print(f"[ERROR] 取水待送佇列處理失敗：{exc}", flush=True)
            self._stop.wait(1.0)

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3.5)
