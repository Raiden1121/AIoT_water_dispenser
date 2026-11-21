"""YuNet + SFace utilities for offline photo enrollment and recognition.

Local-only, CPU-based inference. Keep biometric data private.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models"
DB_PATH = ROOT / "data" / "faces_sface.sqlite3"
DETECT_MODEL = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
RECOG_MODEL = MODEL_DIR / "face_recognition_sface_2021dec.onnx"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def load_models():
    missing = [p for p in (DETECT_MODEL, RECOG_MODEL) if not p.is_file()]
    if missing:
        raise RuntimeError("找不到模型檔案：" + ", ".join(str(p) for p in missing))
    detector = cv2.FaceDetectorYN.create(
        str(DETECT_MODEL), "", (320, 320), score_threshold=0.80,
        nms_threshold=0.3, top_k=5000,
    )
    recognizer = cv2.FaceRecognizerSF.create(str(RECOG_MODEL), "")
    return detector, recognizer


def read_image(path: Path):
    # Unicode-compatible file loading; resize huge phone photos for speed.
    pixels = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(pixels, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("無法讀取圖片（請確認是 JPG/PNG，不是 HEIC）：" + str(path))
    h, w = img.shape[:2]
    max_side = max(w, h)
    if max_side > 1600:
        scale = 1600 / max_side
        img = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return img


def extract_feature(detector, recognizer, image):
    height, width = image.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(image)
    if faces is None or len(faces) == 0:
        raise ValueError("沒有找到人臉，請改用五官清楚的照片")
    if len(faces) != 1:
        raise ValueError(f"照片中找到 {len(faces)} 張臉，請每張照片只放一個人")
    aligned = recognizer.alignCrop(image, faces[0])
    feature = np.asarray(recognizer.feature(aligned), dtype=np.float32).reshape(1, -1)
    if feature.shape[1] != 128 or not np.isfinite(feature).all():
        raise ValueError("人臉特徵格式異常，請換一張照片")
    return feature


def open_database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS people (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS face_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_id INTEGER NOT NULL,
            source_name TEXT NOT NULL,
            embedding BLOB NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(person_id) REFERENCES people(id)
        )
    """)
    conn.commit()
    return conn


def serialize_feature(feature):
    return np.asarray(feature, dtype="<f4").reshape(-1).tobytes()


def deserialize_feature(data):
    feat = np.frombuffer(data, dtype="<f4")
    if feat.size != 128:
        raise ValueError("資料庫中的人臉特徵長度不是 128")
    return feat.reshape(1, 128).copy()
