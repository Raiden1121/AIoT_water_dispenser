"""Loopback-only YuNet/SFace worker for browser camera login.

This service never opens a Pi camera or writes uploaded images to disk.
"""
from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "1000000")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

if __package__:
    from .face_photo_utils import load_models
    from .face_store import load_registered_people
    from .live_recognize import extract_face_feature, match_person_feature
else:
    from face_photo_utils import load_models
    from face_store import load_registered_people
    from live_recognize import extract_face_feature, match_person_feature

MAX_BYTES = 512 * 1024
MAX_PIXELS = 1_000_000


def recognize_jpeg(jpeg: bytes, detector, recognizer, people) -> dict:
    if not isinstance(jpeg, bytes) or len(jpeg) < 4 or len(jpeg) > MAX_BYTES:
        raise ValueError("JPEG size invalid")
    if not jpeg.startswith(b"\xff\xd8"):
        raise ValueError("JPEG header invalid")
    image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("JPEG decoding failed")
    height, width = image.shape[:2]
    if width * height > MAX_PIXELS:
        raise ValueError("JPEG dimensions too large")

    detector.setInputSize((width, height))
    _, faces = detector.detect(image)
    if faces is None or len(faces) == 0:
        return {"person_id": None, "reason": "no_face"}
    if len(faces) != 1:
        return {"person_id": None, "reason": "multiple_faces"}

    feature = extract_face_feature(recognizer, image, faces[0])
    person_id, _score = match_person_feature(feature, people, recognizer, threshold=0.50)
    if person_id is None:
        return {"person_id": None, "reason": "unknown"}
    return {"person_id": int(person_id), "reason": "matched"}


def make_handler(detector, recognizer, people):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format, *_args):
            pass  # Do not log camera frames or per-request identity details.

        def respond(self, status: int, payload: dict):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self.respond(200, {"status": "ok"})
            else:
                self.respond(404, {"error": "not_found"})

        def do_POST(self):
            if self.path != "/recognize":
                return self.respond(404, {"error": "not_found"})
            if self.headers.get("Content-Type") != "image/jpeg":
                return self.respond(415, {"error": "invalid_image"})
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self.respond(400, {"error": "invalid_image"})
            if length < 4 or length > MAX_BYTES:
                return self.respond(413, {"error": "invalid_image"})
            self.connection.settimeout(3)
            try:
                frame = self.rfile.read(length)
            except TimeoutError:
                return self.respond(408, {"error": "request_timeout"})
            try:
                result = recognize_jpeg(frame, detector, recognizer, people)
            except (ValueError, cv2.error):
                return self.respond(400, {"error": "invalid_image"})
            return self.respond(200, result)

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Local browser face-login inference worker")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be 1024..65535")
    detector, recognizer = load_models()
    people = load_registered_people()
    server = HTTPServer(("127.0.0.1", args.port), make_handler(detector, recognizer, people))
    print(f"[face-login] ready on 127.0.0.1:{args.port}, people={len(people)}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
