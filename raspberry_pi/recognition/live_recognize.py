"""Live local YuNet + SFace recognition from a webcam."""
from __future__ import annotations

import argparse
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
import os
from pathlib import Path
import signal
import sys
import time
from typing import Protocol
from uuid import uuid4

import cv2
import numpy as np

if __package__:
    from .face_photo_utils import DB_PATH, load_models
    from .face_store import RegisteredPerson, load_registered_people
    from .lcd_display import FaceOverlay, LcdDisplay, orient_pi_frame
    from .lcd_qr_schedule import LcdQrSchedule
    from .pir_wake import NoFaceTimeout, PirInput, PirWakeTimer
    from .recognition_handoff import RecognitionHandoff, RecognitionHandoffGate
    from .flow_measurement import FlowConfig, FlowMeasurementError, FlowSession
    from .flow_idle import FlowIdleTimer
    from .flow_pulse import FlowPulseCounter
    from .water_reporter import FlowRecordSession, WaterRecordReporter, WaterReportConfig
    from .identity import (
        AMBIGUITY_MARGIN,
        DEFAULT_THRESHOLD,
        IdentityObservation,
        IdentityStatus,
        classify_person_scores,
        make_identity_observation,
    )
else:  # Support ``python live_recognize.py`` from the recognition directory.
    from face_photo_utils import DB_PATH, load_models
    from face_store import RegisteredPerson, load_registered_people
    from lcd_display import FaceOverlay, LcdDisplay, orient_pi_frame
    from lcd_qr_schedule import LcdQrSchedule
    from pir_wake import NoFaceTimeout, PirInput, PirWakeTimer
    from recognition_handoff import RecognitionHandoff, RecognitionHandoffGate
    from flow_measurement import FlowConfig, FlowMeasurementError, FlowSession
    from flow_idle import FlowIdleTimer
    from flow_pulse import FlowPulseCounter
    from water_reporter import FlowRecordSession, WaterRecordReporter, WaterReportConfig
    from identity import (
        AMBIGUITY_MARGIN,
        DEFAULT_THRESHOLD,
        IdentityObservation,
        IdentityStatus,
        classify_person_scores,
        make_identity_observation,
    )


UNKNOWN = "Unknown"
HISTORY_SIZE = 5
STABLE_VOTES = 2


class CameraSource(Protocol):
    """Small common interface for OpenCV and Picamera2 frame sources."""

    def read(self) -> tuple[bool, np.ndarray | None]: ...

    def release(self) -> None: ...


class Picamera2Source:
    """Capture CSI frames from libcamera while keeping OpenCV's BGR contract."""

    def __init__(self, camera_index: int, width: int, height: int):
        try:
            from picamera2 import Picamera2
        except ImportError as exc:
            raise RuntimeError(
                "找不到 Picamera2；請在 Raspberry Pi 的系統 Python 安裝並確認可匯入。"
            ) from exc

        cameras = Picamera2.global_camera_info()
        if camera_index >= len(cameras):
            raise RuntimeError(
                f"Picamera2 找不到相機 index={camera_index}；目前偵測到 {len(cameras)} 台。"
            )

        self.camera_name = str(cameras[camera_index].get("Model", "CSI camera"))
        self._camera = None
        self._started = False
        try:
            self._camera = Picamera2(camera_num=camera_index)
            configuration = self._camera.create_video_configuration(
                main={"size": (width, height), "format": "RGB888"},
                buffer_count=4,
                queue=False,
            )
            self._camera.configure(configuration)
            self._camera.start()
            self._started = True
        except Exception as exc:
            self.release()
            raise RuntimeError(
                f"無法啟動 Picamera2 index={camera_index}：{exc}"
            ) from exc

    def read(self) -> tuple[bool, np.ndarray | None]:
        if not self._started or self._camera is None:
            return False, None
        try:
            # Picamera2's RGB888 array layout is BGR, matching OpenCV's frame contract.
            frame = self._camera.capture_array("main")
        except Exception as exc:
            raise RuntimeError(f"Picamera2 擷取影格失敗：{exc}") from exc
        if frame is None or frame.ndim != 3 or frame.shape[2] != 3:
            return False, None
        return True, frame

    def release(self) -> None:
        if self._camera is None:
            return
        camera = self._camera
        self._camera = None
        try:
            if self._started:
                camera.stop()
        finally:
            self._started = False
            camera.close()


def orient_frame(
    frame_bgr: np.ndarray,
    camera_backend: str,
    usb_rotate: int = 0,
    usb_mirror: bool = False,
) -> np.ndarray:
    """Orient the source frame before both detection and LCD annotation."""
    if camera_backend == "picamera2":
        return orient_pi_frame(frame_bgr)
    if usb_rotate:
        rotation = {
            90: cv2.ROTATE_90_CLOCKWISE,
            180: cv2.ROTATE_180,
            270: cv2.ROTATE_90_COUNTERCLOCKWISE,
        }[usb_rotate]
        frame_bgr = cv2.rotate(frame_bgr, rotation)
    if usb_mirror:
        frame_bgr = cv2.flip(frame_bgr, 1)
    return np.ascontiguousarray(frame_bgr)


def load_registered_features(database_path: Path = DB_PATH) -> dict[str, list[np.ndarray]]:
    """Compatibility view for callers that still group features by display name."""
    people = load_registered_people(database_path)
    return {person.name: list(person.features) for person in people.values()}


def classify_scores(
    scores: dict[str, float],
    threshold: float = DEFAULT_THRESHOLD,
    ambiguity_margin: float = AMBIGUITY_MARGIN,
) -> tuple[str, float]:
    """Apply recognize_photo.py's threshold and close-runner-up rejection rules."""
    if not scores:
        return UNKNOWN, -1.0

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_name, best_score = ranked[0]
    if not math.isfinite(best_score) or best_score < threshold:
        return UNKNOWN, best_score
    if len(ranked) > 1 and best_score - ranked[1][1] < ambiguity_margin:
        return UNKNOWN, best_score
    return best_name, best_score


class RecognitionSmoother:
    """Confirm an identity from a short result window owned by one face track."""

    def __init__(self, history_size: int = HISTORY_SIZE, min_votes: int = STABLE_VOTES):
        if history_size < 1:
            raise ValueError("history_size 必須大於 0")
        if min_votes < 1 or min_votes > history_size:
            raise ValueError("min_votes 必須介於 1 和 history_size 之間")
        self._history: deque[tuple[str, float]] = deque(maxlen=history_size)
        self.min_votes = min_votes
        self.name = UNKNOWN
        self.similarity: float | None = None

    def observe(self, name: str, similarity: float) -> str:
        self._history.append((name, similarity))
        counts = Counter(result_name for result_name, _ in self._history)
        winner, votes = counts.most_common(1)[0]
        next_votes = counts.most_common(2)[1][1] if len(counts) > 1 else 0

        if votes >= self.min_votes and votes > next_votes:
            self.name = winner
            self.similarity = next(
                score for result_name, score in reversed(self._history) if result_name == winner
            )
        elif self.name == UNKNOWN:
            self.similarity = similarity
        return self.name


def box_iou(first: tuple[float, float, float, float], second: tuple[float, float, float, float]) -> float:
    first_x1, first_y1, first_w, first_h = first
    second_x1, second_y1, second_w, second_h = second
    intersection_x1 = max(first_x1, second_x1)
    intersection_y1 = max(first_y1, second_y1)
    intersection_x2 = min(first_x1 + first_w, second_x1 + second_w)
    intersection_y2 = min(first_y1 + first_h, second_y1 + second_h)
    intersection = max(0.0, intersection_x2 - intersection_x1) * max(
        0.0, intersection_y2 - intersection_y1
    )
    union = first_w * first_h + second_w * second_h - intersection
    return intersection / union if union > 0 else 0.0


@dataclass
class FaceTrack:
    id: int
    box: tuple[float, float, float, float]
    missed_frames: int = 0
    frames_until_recognition: int = 0
    smoother: RecognitionSmoother = field(default_factory=RecognitionSmoother)


class FaceTracker:
    """Associate detections across frames so faces keep separate result histories."""

    def __init__(self, max_missing_frames: int = 10, iou_threshold: float = 0.10):
        self.max_missing_frames = max_missing_frames
        self.iou_threshold = iou_threshold
        self._next_id = 1
        self._tracks: dict[int, FaceTrack] = {}

    def update(self, boxes: list[tuple[float, float, float, float]]) -> list[FaceTrack]:
        associations: list[tuple[float, int, int]] = []
        for detection_index, box in enumerate(boxes):
            for track_id, track in self._tracks.items():
                overlap = box_iou(box, track.box)
                if overlap >= self.iou_threshold:
                    associations.append((overlap, detection_index, track_id))

        associations.sort(reverse=True)
        detection_to_track: dict[int, FaceTrack] = {}
        matched_track_ids: set[int] = set()
        for _, detection_index, track_id in associations:
            if detection_index in detection_to_track or track_id in matched_track_ids:
                continue
            detection_to_track[detection_index] = self._tracks[track_id]
            matched_track_ids.add(track_id)

        for track_id, track in list(self._tracks.items()):
            if track_id not in matched_track_ids:
                track.missed_frames += 1
                if track.missed_frames > self.max_missing_frames:
                    del self._tracks[track_id]

        current_tracks: list[FaceTrack] = []
        for detection_index, box in enumerate(boxes):
            track = detection_to_track.get(detection_index)
            if track is None:
                track = FaceTrack(id=self._next_id, box=box)
                self._next_id += 1
                self._tracks[track.id] = track
            else:
                track.box = box
                track.missed_frames = 0
            current_tracks.append(track)
        return current_tracks


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="使用攝影機即時辨識已註冊人臉")
    camera_choice = parser.add_mutually_exclusive_group()
    camera_choice.add_argument("--camera", type=int, default=0, help="攝影機 index，預設 0")
    camera_choice.add_argument(
        "--camera-device", help="OpenCV USB 攝影機裝置路徑，例如 /dev/v4l/by-id/..."
    )
    parser.add_argument(
        "--usb-rotate", type=int, choices=(0, 90, 180, 270), default=0,
        help="USB 攝影機畫面順時針旋轉角度，預設 0",
    )
    parser.add_argument("--usb-mirror", action="store_true", help="水平鏡像 USB 攝影機畫面")
    parser.add_argument(
        "--camera-backend",
        choices=("opencv", "picamera2"),
        default="opencv",
        help="影格來源；Pi 排線相機使用 picamera2，預設 opencv",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="不開 OpenCV 視窗；在終端輸出身分狀態，適用 SSH／無桌面環境",
    )
    parser.add_argument(
        "--lcd",
        action="store_true",
        help="在已驗證的 240x320 SPI LCD 上顯示相機畫面與辨識結果",
    )
    parser.add_argument(
        "--pir-gpio",
        type=int,
        help="啟用 PIR 待機喚醒；填 BCM GPIO 編號，例如 27（實體 Pin 13）",
    )
    parser.add_argument(
        "--pir-hold-seconds",
        type=float,
        default=30.0,
        help="PIR 回到低電位後維持相機開啟的秒數，預設 30",
    )
    parser.add_argument(
        "--pir-arm-low-seconds",
        type=float,
        default=0.0,
        help="啟動及結束計量後，先等 PIR 持續低位指定秒數再接受新觸發",
    )
    parser.add_argument(
        "--no-face-standby-seconds",
        type=float,
        help="PIR 開相機後連續指定秒數沒偵測到人臉就回待機，並等 PIR 重新觸發；"
             "須搭配大於 0 的 --pir-arm-low-seconds",
    )
    parser.add_argument(
        "--recognized-hold-seconds",
        type=float,
        default=5.0,
        help="PIR 模式下辨識到同一位已註冊者後繼續確認的秒數，預設 5",
    )
    parser.add_argument(
        "--flow-config",
        type=Path,
        help="啟用校正後的流量顯示；指定本機 flow.toml（須同時使用 --pir-gpio 和 --lcd）",
    )
    parser.add_argument(
        "--flow-estimate-config",
        type=Path,
        help="啟用暫定係數的估計 mL 顯示；flow.toml 須明確標記 calibration_confirmed=false",
    )
    parser.add_argument(
        "--flow-raw-gpio",
        type=int,
        help="診斷時顯示本次原始脈波數；不可與其他流量模式同用",
    )
    parser.add_argument(
        "--water-report-config", type=Path,
        help="取水紀錄上傳設定；normal 只可搭配 mL 流量模式，off 可用於測試",
    )
    parser.add_argument(
        "--dashboard-url",
        help="LCD QR 的同 Wi-Fi HTTPS 網站網址，例如 https://172.20.10.14/dashboard",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_THRESHOLD,
        help="SFace cosine 相似度門檻，預設沿用 recognize_photo.py 的 0.50",
    )
    parser.add_argument(
        "--detect-threshold",
        type=float,
        default=0.80,
        help="YuNet 人臉偵測分數門檻，預設 0.80",
    )
    parser.add_argument("--width", type=int, default=640, help="攝影機擷取寬度，預設 640")
    parser.add_argument("--height", type=int, default=480, help="攝影機擷取高度，預設 480")
    parser.add_argument(
        "--recognition-interval",
        type=int,
        default=3,
        help="每張臉每幾個影格執行一次 SFace 比對，預設 3",
    )
    parser.add_argument(
        "--max-recognition-fps",
        type=float,
        help="限制相機辨識每秒處理的影格數；未指定時不限制",
    )
    args = parser.parse_args(argv)
    if not -1.0 <= args.threshold <= 1.0:
        parser.error("--threshold 必須介於 -1 與 1")
    if not 0.0 <= args.detect_threshold <= 1.0:
        parser.error("--detect-threshold 必須介於 0 與 1")
    if args.width < 1 or args.height < 1:
        parser.error("--width 和 --height 必須大於 0")
    if args.camera < 0:
        parser.error("--camera 必須是非負 index")
    if args.camera_device is not None and args.camera_backend != "opencv":
        parser.error("--camera-device 僅支援 --camera-backend opencv")
    if args.camera_backend != "opencv" and (args.usb_rotate or args.usb_mirror):
        parser.error("USB 畫面方向選項僅支援 --camera-backend opencv")
    if args.recognition_interval < 1:
        parser.error("--recognition-interval 必須大於 0")
    if args.max_recognition_fps is not None and (
        not math.isfinite(args.max_recognition_fps) or args.max_recognition_fps <= 0
    ):
        parser.error("--max-recognition-fps 必須是大於 0 的有限數值")
    if args.pir_gpio is not None and not 0 <= args.pir_gpio <= 27:
        parser.error("--pir-gpio 必須是 0 到 27 的 BCM GPIO 編號")
    if not math.isfinite(args.pir_hold_seconds) or args.pir_hold_seconds <= 0:
        parser.error("PIR 保持時間必須大於 0")
    if not math.isfinite(args.pir_arm_low_seconds) or args.pir_arm_low_seconds < 0:
        parser.error("PIR 待機低位時間必須是非負數")
    if not math.isfinite(args.recognized_hold_seconds) or args.recognized_hold_seconds <= 0:
        parser.error("辨識保持時間必須大於 0")
    if args.no_face_standby_seconds is not None:
        if not math.isfinite(args.no_face_standby_seconds) or args.no_face_standby_seconds <= 0:
            parser.error("--no-face-standby-seconds 必須大於 0")
        if args.pir_gpio is None:
            parser.error("--no-face-standby-seconds 必須同時使用 --pir-gpio")
        if args.pir_arm_low_seconds <= 0:
            # Without a re-arm, a PIR that is still high would reopen the camera at once.
            parser.error("--no-face-standby-seconds 須搭配大於 0 的 --pir-arm-low-seconds")
    if args.lcd and args.headless:
        parser.error("--lcd 與 --headless 只能擇一")
    if args.flow_config is not None and (args.pir_gpio is None or not args.lcd):
        parser.error("--flow-config 必須同時使用 --pir-gpio 與 --lcd")
    if args.flow_estimate_config is not None:
        if args.flow_config is not None:
            parser.error("--flow-estimate-config 不可與 --flow-config 同用")
        if args.pir_gpio is None or not args.lcd:
            parser.error("--flow-estimate-config 必須同時使用 --pir-gpio 與 --lcd")
    if args.flow_raw_gpio is not None:
        if args.flow_config is not None or args.flow_estimate_config is not None:
            parser.error("--flow-raw-gpio 不可與其他流量模式同用")
        if args.pir_gpio is None or not args.lcd:
            parser.error("--flow-raw-gpio 必須同時使用 --pir-gpio 與 --lcd")
        if not 0 <= args.flow_raw_gpio <= 27 or args.flow_raw_gpio == args.pir_gpio:
            parser.error("--flow-raw-gpio 必須是 0 到 27 且與 PIR 不同的 BCM GPIO")
    if args.water_report_config is not None and not (args.flow_config or args.flow_estimate_config):
        parser.error("--water-report-config 須搭配 mL 流量模式")
    return args


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def open_camera(
    camera_index: int | str,
    width: int,
    height: int,
    camera_backend: str = "opencv",
) -> tuple[CameraSource, str]:
    if camera_backend == "picamera2":
        if not isinstance(camera_index, int):
            raise ValueError("Picamera2 攝影機必須使用 index")
        camera = Picamera2Source(camera_index, width, height)
        return camera, f"Picamera2 {camera.camera_name}"

    is_macos = sys.platform == "darwin"
    backend = cv2.CAP_V4L2 if isinstance(camera_index, str) else (
        cv2.CAP_AVFOUNDATION if is_macos else cv2.CAP_ANY
    )
    camera = cv2.VideoCapture(camera_index, backend)
    if not camera.isOpened():
        camera.release()
        message = f"無法開啟攝影機 {camera_index}。請確認攝影機已連接且沒有被其他程式占用。"
        if is_macos:
            message += " macOS 請在「系統設定 → 隱私權與安全性 → 相機」允許 Terminal 或 IDE 使用攝影機。"
        raise RuntimeError(message)

    camera.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    camera_name = "MacBook Camera" if is_macos and camera_index == 0 else f"Camera {camera_index}"
    return camera, camera_name


def extract_face_feature(recognizer, frame: np.ndarray, face: np.ndarray) -> np.ndarray:
    aligned = recognizer.alignCrop(frame, face)
    feature = np.asarray(recognizer.feature(aligned), dtype=np.float32).reshape(1, -1)
    if feature.shape[1] != 128 or not np.isfinite(feature).all():
        raise ValueError("SFace 人臉特徵格式異常")
    return feature


def match_feature(
    probe: np.ndarray,
    registered: dict[str, list[np.ndarray]],
    recognizer,
    threshold: float,
) -> tuple[str, float]:
    scores: dict[str, float] = {}
    for name, samples in registered.items():
        scores[name] = max(
            float(recognizer.match(probe, sample, cv2.FaceRecognizerSF_FR_COSINE))
            for sample in samples
        )
    return classify_scores(scores, threshold)


def score_person_feature(
    probe: np.ndarray,
    registered: dict[int, RegisteredPerson],
    recognizer,
) -> dict[int, float]:
    """Compare one probe with every registered sample, retaining stable person IDs."""
    scores: dict[int, float] = {}
    for person_id, person in registered.items():
        if person.person_id != person_id:
            raise ValueError("Face Store key 與 RegisteredPerson.person_id 不一致")
        if not person.features:
            continue
        scores[person_id] = max(
            float(recognizer.match(probe, sample, cv2.FaceRecognizerSF_FR_COSINE))
            for sample in person.features
        )
    return scores


def match_person_feature(
    probe: np.ndarray,
    registered: dict[int, RegisteredPerson],
    recognizer,
    threshold: float,
) -> tuple[int | None, float | None]:
    """Return a stable ``people.id`` and score using the shared rejection rules."""
    return classify_person_scores(
        score_person_feature(probe, registered, recognizer),
        threshold=threshold,
        ambiguity_margin=AMBIGUITY_MARGIN,
    )


def draw_frame(
    frame: np.ndarray,
    faces: np.ndarray | None,
    tracks: list[FaceTrack],
    camera_name: str,
    fps: float,
    registered_count: int,
) -> np.ndarray:
    height, width = frame.shape[:2]
    for face, track in zip(faces if faces is not None else [], tracks):
        x, y, box_width, box_height = (int(round(value)) for value in face[:4])
        x1 = max(0, min(width - 1, x))
        y1 = max(0, min(height - 1, y))
        x2 = max(x1 + 1, min(width - 1, x + box_width))
        y2 = max(y1 + 1, min(height - 1, y + box_height))
        color = (0, 255, 0) if track.smoother.name != UNKNOWN else (0, 0, 255)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

        similarity = track.smoother.similarity
        score_text = f"Similarity: {similarity:.2f}" if similarity is not None else "Similarity: --"
        label_top = max(0, y1 - 42)
        cv2.rectangle(frame, (x1, label_top), (min(width - 1, x1 + 210), y1), color, -1)
        cv2.putText(frame, track.smoother.name, (x1 + 5, max(16, label_top + 17)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 2, cv2.LINE_AA)
        cv2.putText(frame, score_text, (x1 + 5, max(33, label_top + 36)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 1, cv2.LINE_AA)

    status = [
        f"Camera: {camera_name}",
        f"FPS: {fps:.1f}",
        f"Registered users: {registered_count}",
    ]
    for index, text in enumerate(status):
        y = 25 + index * 25
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.58,
                    (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(frame, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.58,
                    (255, 255, 255), 1, cv2.LINE_AA)
    footer = "Press Q or ESC to quit"
    cv2.putText(frame, footer, (10, max(20, height - 12)), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(frame, footer, (10, max(20, height - 12)), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return frame


def main(
    argv: list[str] | None = None,
    *,
    observation_sink: Callable[[IdentityObservation], None] | None = None,
    handoff_sink: Callable[[RecognitionHandoff], None] | None = None,
) -> int:
    """Run the existing GUI CLI and optionally publish fail-closed frame observations.

    ``observation_sink`` is called synchronously and must be non-blocking. The future
    camera worker can use the same ``IdentityObservation`` contract without exposing
    names as identity keys.
    """
    args = parse_args(argv)
    flow_estimated = args.flow_estimate_config is not None
    flow_config_path = args.flow_estimate_config if flow_estimated else args.flow_config
    flow_config: FlowConfig | None = None
    if flow_config_path is not None:
        try:
            flow_config = FlowConfig.from_toml(
                flow_config_path, require_confirmed=not flow_estimated
            )
            if flow_config.gpio == args.pir_gpio:
                raise FlowMeasurementError("流量 GPIO 與 PIR GPIO 不可相同")
        except (OSError, ValueError) as exc:
            print(f"[ERROR] 流量設定無效：{exc}", file=sys.stderr)
            return 1
    flow_gpio = flow_config.gpio if flow_config is not None else args.flow_raw_gpio
    report_config = WaterReportConfig(mode="off")
    if args.water_report_config is not None:
        try:
            report_config = WaterReportConfig.from_toml(args.water_report_config)
        except (OSError, ValueError) as exc:
            print(f"[ERROR] 取水上傳設定無效：{exc}", file=sys.stderr)
            return 1
    try:
        registered = load_registered_people(DB_PATH)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    try:
        detector, recognizer = load_models()
        detector.setScoreThreshold(args.detect_threshold)
    except Exception as exc:
        print(f"[ERROR] YuNet/SFace 模型載入失敗：{exc}", file=sys.stderr)
        return 1

    lcd: LcdDisplay | None = None
    if args.lcd:
        try:
            lcd = LcdDisplay(dashboard_url=args.dashboard_url) if args.dashboard_url else LcdDisplay()
        except (OSError, ValueError) as exc:
            print(f"[ERROR] 無法開啟 LCD：{exc}", file=sys.stderr)
            return 1

    pir: PirInput | None = None
    flow_counter: FlowPulseCounter | None = None
    flow_session: FlowSession | None = None
    flow_idle_timer: FlowIdleTimer | None = None
    flow_completion_timer: FlowIdleTimer | None = None
    record_session: FlowRecordSession | None = None
    reporter: WaterRecordReporter | None = None
    raw_flow_start_pulses: int | None = None
    flow_person_name: str | None = None
    flow_fault = False
    last_flow_display: int | None = None
    last_flow_volume: float | None = None
    last_flow_logged_value: int | None = None
    last_flow_log_at: float | None = None
    volume_log_prefix = "[估計裝水量]" if flow_estimated else "[裝水量]"
    qr_enabled = bool(args.dashboard_url and lcd is not None and lcd.has_dashboard_qr)
    if args.dashboard_url and not qr_enabled:
        print("[WARN] 網站 QR 無法產生；辨識與流量計仍繼續運作", flush=True)
    lcd_schedule: LcdQrSchedule | None = None
    last_idle_screen: str | None = None
    wake_timer: PirWakeTimer | None = None
    no_face_timer: NoFaceTimeout | None = None
    handoff_gate: RecognitionHandoffGate | None = None
    if args.pir_gpio is not None:
        try:
            pir = PirInput(args.pir_gpio)
            wake_timer = PirWakeTimer(args.pir_hold_seconds, args.pir_arm_low_seconds)
            handoff_gate = RecognitionHandoffGate(args.recognized_hold_seconds)
        except Exception as exc:
            if lcd is not None:
                lcd.close()
            print(f"[ERROR] 無法開啟 PIR GPIO：{exc}", file=sys.stderr)
            return 1

    if flow_gpio is not None:
        try:
            flow_counter = FlowPulseCounter(flow_gpio)
        except Exception as exc:
            if pir is not None:
                pir.close()
            if lcd is not None:
                lcd.close()
            print(f"[ERROR] 無法開啟流量 GPIO：{exc}", file=sys.stderr)
            return 1

    camera: CameraSource | None = None
    camera_name = ""
    if pir is None:
        try:
            camera, camera_name = open_camera(
                args.camera_device or args.camera, args.width, args.height, args.camera_backend
            )
        except (RuntimeError, cv2.error) as exc:
            if lcd is not None:
                lcd.close()
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1

    if report_config.mode == "normal":
        try:
            assert report_config.token_file is not None
            assert report_config.outbox_path is not None
            assert report_config.api_url is not None
            token = report_config.token_file.read_text(encoding="utf-8").strip()
            reporter = WaterRecordReporter(report_config.outbox_path, report_config.api_url, token)
            for interrupted_id in reporter.recover_interrupted():
                print(f"[WARN] 未完成計量 session_id={interrupted_id}，未上傳", flush=True)
            reporter.start()
            print("[取水上傳] 一般取水模式已啟用", flush=True)
        except (OSError, ValueError) as exc:
            print(f"[ERROR] 無法啟動取水上傳：{exc}", file=sys.stderr)
            if camera is not None:
                camera.release()
            if flow_counter is not None:
                flow_counter.close()
            if pir is not None:
                pir.close()
            if lcd is not None:
                lcd.close()
            return 1

    tracker = FaceTracker()
    window_name = "YuNet + SFace Live Recognition"
    fps = 0.0
    failed_reads = 0
    exit_code = 0
    resume_requested = False
    resume_reason = "completed"
    previous_resume_handler = None
    last_headless_status: str | None = None
    print(
        f"已載入 {len(registered)} 位使用者、"
        f"{sum(len(person.features) for person in registered.values())} 筆人臉特徵"
    )

    try:
        if handoff_gate is not None:
            def request_resume(_signal_number, _frame) -> None:
                nonlocal resume_requested, resume_reason
                if handoff_gate.waiting_for_dispense and not flow_fault:
                    resume_requested = True
                    resume_reason = "manual"

            previous_resume_handler = signal.signal(signal.SIGUSR1, request_resume)
            print(f"辨識程序 PID={os.getpid()}；出水結束模擬命令：kill -USR1 {os.getpid()}", flush=True)
        if not args.headless and lcd is None:
            cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        if pir is not None and lcd is not None:
            lcd.show_standby()
            last_idle_screen = "standby_drop"
            if qr_enabled:
                lcd_schedule = LcdQrSchedule(time.monotonic())
        while True:
            if pir is not None:
                assert handoff_gate is not None
                if handoff_gate.waiting_for_dispense:
                    if flow_fault:
                        time.sleep(0.1)
                        continue
                    if resume_requested:
                        completed_name = flow_person_name
                        completed_volume: float | None = None
                        if flow_session is not None:
                            assert flow_counter is not None
                            try:
                                total = flow_counter.total_pulses()
                                final_volume = flow_session.volume_ml(total)
                                if record_session is not None:
                                    assert reporter is not None
                                    if record_session.observe(total, utc_now_iso()):
                                        reporter.mark_active(record_session.session_id)
                                    record = record_session.finish(final_volume, resume_reason)
                                    if record is not None:
                                        reporter.enqueue(record)
                                        print(
                                            f"[取水上傳] 已排入待送佇列 session_id={record_session.session_id} "
                                            f"{record['volume_ml']:.1f} mL",
                                            flush=True,
                                        )
                                    reporter.clear_active(record_session.session_id)
                                last_flow_volume = final_volume
                                if resume_reason == "completed" and final_volume > 0:
                                    completed_volume = final_volume
                            except (OSError, RuntimeError, ValueError, FlowMeasurementError) as exc:
                                print(f"[ERROR] 本次取水無法保存：{exc}", file=sys.stderr)
                                flow_fault = True
                                assert lcd is not None
                                lcd.show_flow_error()
                                continue
                        if flow_session is not None and last_flow_volume is not None:
                            print(
                                f"{volume_log_prefix} 本次結束 {last_flow_volume:.1f} mL",
                                flush=True,
                            )
                        handoff_gate.resume_after_dispense()
                        resume_requested = False
                        resume_reason = "completed"
                        flow_session = None
                        record_session = None
                        flow_idle_timer = None
                        flow_completion_timer = None
                        raw_flow_start_pulses = None
                        flow_person_name = None
                        last_flow_display = None
                        last_flow_volume = None
                        last_flow_logged_value = None
                        last_flow_log_at = None
                        wake_timer = PirWakeTimer(args.pir_hold_seconds, args.pir_arm_low_seconds)
                        if lcd is not None:
                            if completed_volume is not None:
                                now = time.monotonic()
                                if lcd_schedule is None:
                                    lcd_schedule = LcdQrSchedule(now)
                                lcd_schedule.enter_summary(now)
                                lcd.show_flow_completion(completed_volume, person_name=completed_name)
                                last_idle_screen = "summary"
                            else:
                                lcd.show_standby()
                                last_idle_screen = "standby_drop"
                                if lcd_schedule is not None:
                                    lcd_schedule.enter_standby(time.monotonic())
                    else:
                        if flow_session is not None:
                            assert flow_counter is not None and lcd is not None
                            try:
                                total = flow_counter.total_pulses()
                                volume = flow_session.volume_ml(total)
                                if record_session is not None and record_session.observe(total, utc_now_iso()):
                                    assert reporter is not None
                                    reporter.mark_active(record_session.session_id)
                                rounded = round(volume)
                                if rounded != last_flow_display:
                                    if flow_estimated:
                                        lcd.show_flow_volume(volume, estimated=True, person_name=flow_person_name)
                                    else:
                                        lcd.show_flow_volume(volume, person_name=flow_person_name)
                                    last_flow_display = rounded
                                last_flow_volume = volume
                                now = time.monotonic()
                                if (
                                    rounded != last_flow_logged_value
                                    and last_flow_log_at is not None
                                    and now - last_flow_log_at >= 1.0
                                ):
                                    print(f"{volume_log_prefix} {rounded} mL", flush=True)
                                    last_flow_logged_value = rounded
                                    last_flow_log_at = now
                                assert flow_idle_timer is not None
                                no_flow_timed_out = flow_idle_timer.observe(total, now)
                                assert flow_completion_timer is not None
                                completion_timed_out = flow_completion_timer.observe(total, now)
                                if (
                                    (total > flow_session.start_pulses and completion_timed_out)
                                    or (total == flow_session.start_pulses and no_flow_timed_out)
                                ):
                                    resume_requested = True
                            except (OSError, RuntimeError, FlowMeasurementError) as exc:
                                print(f"[ERROR] 流量計讀值失敗：{exc}", file=sys.stderr)
                                flow_fault = True
                                lcd.show_flow_error()
                        elif raw_flow_start_pulses is not None:
                            assert flow_counter is not None and lcd is not None
                            try:
                                total = flow_counter.total_pulses()
                                if total < raw_flow_start_pulses:
                                    raise FlowMeasurementError("流量脈波讀值倒退")
                                count = total - raw_flow_start_pulses
                                if count != last_flow_display:
                                    lcd.show_flow_pulses(count, person_name=flow_person_name)
                                    last_flow_display = count
                                assert flow_idle_timer is not None
                                if flow_idle_timer.observe(total, time.monotonic()):
                                    resume_requested = True
                            except (OSError, RuntimeError, FlowMeasurementError) as exc:
                                print(f"[ERROR] 流量計讀值失敗：{exc}", file=sys.stderr)
                                flow_fault = True
                                lcd.show_flow_error()
                        time.sleep(0.1)
                        continue
                if lcd_schedule is not None and camera is None:
                    screen = lcd_schedule.screen(time.monotonic())
                    if screen == "summary":
                        time.sleep(0.1)
                        continue
                    target = screen if qr_enabled else "standby_drop"
                    if target != last_idle_screen and lcd is not None:
                        if target == "standby_qr":
                            lcd.show_standby_qr()
                        else:
                            lcd.show_standby()
                        last_idle_screen = target
                try:
                    motion = pir.read_pir_motion()
                    if motion is None:
                        raise RuntimeError("PIR 訊號無法讀取")
                    assert wake_timer is not None
                    should_run = wake_timer.update(motion, time.monotonic())
                except Exception as exc:
                    print(f"[ERROR] PIR 讀取失敗：{exc}", file=sys.stderr)
                    exit_code = 1
                    if observation_sink is not None:
                        observation_sink(
                            make_identity_observation(
                                {}, face_count=0, observed_monotonic=time.monotonic(),
                                camera_error=True,
                            )
                        )
                    if lcd is not None:
                        lcd.show_blank("PIR error")
                    break
                if not should_run:
                    if camera is not None:
                        if observation_sink is not None:
                            observation_sink(
                                make_identity_observation(
                                    {}, face_count=0, observed_monotonic=time.monotonic()
                                )
                            )
                        closing_camera = camera
                        camera = None
                        no_face_timer = None
                        try:
                            closing_camera.release()
                        except Exception as exc:
                            print(f"[ERROR] 無法釋放攝影機：{exc}", file=sys.stderr)
                            exit_code = 1
                            break
                        tracker = FaceTracker()
                        handoff_gate.cancel_candidate()
                        if lcd is not None:
                            lcd.show_standby()
                            last_idle_screen = "standby_drop"
                            if lcd_schedule is not None:
                                lcd_schedule.enter_standby(time.monotonic())
                    if not args.headless and lcd is None:
                        key = cv2.waitKey(1) & 0xFF
                        if key in (ord("q"), ord("Q"), 27):
                            break
                    time.sleep(0.1)
                    continue
                if camera is None:
                    try:
                        if qr_enabled and lcd is not None:
                            lcd.show_blank("Recognizing...")
                            last_idle_screen = None
                        camera, camera_name = open_camera(
                            args.camera_device or args.camera, args.width, args.height, args.camera_backend
                        )
                    except (RuntimeError, cv2.error) as exc:
                        print(f"[ERROR] {exc}", file=sys.stderr)
                        if lcd is not None:
                            lcd.show_blank("Camera error")
                        exit_code = 1
                        break
                    tracker = FaceTracker()
                    handoff_gate.cancel_candidate()
                    failed_reads = 0
                    if args.no_face_standby_seconds is not None:
                        no_face_timer = NoFaceTimeout(args.no_face_standby_seconds)
            frame_started = time.perf_counter()
            try:
                ok, frame = camera.read()
            except Exception as exc:
                print(f"[ERROR] {exc}", file=sys.stderr)
                if observation_sink is not None:
                    observation_sink(
                        make_identity_observation(
                            {}, face_count=0, observed_monotonic=time.monotonic(), camera_error=True
                        )
                    )
                if lcd is not None:
                    lcd.show_blank("Camera error")
                exit_code = 1
                break
            if not ok or frame is None:
                failed_reads += 1
                if handoff_gate is not None:
                    handoff_gate.cancel_candidate()
                    tracker = FaceTracker()
                if observation_sink is not None:
                    observation_sink(
                        make_identity_observation(
                            {}, face_count=0, observed_monotonic=time.monotonic(), camera_error=True
                        )
                    )
                if failed_reads >= 5:
                    print("[ERROR] 無法從攝影機讀取影格；請確認攝影機連線與權限。", file=sys.stderr)
                    if lcd is not None:
                        lcd.show_blank("Camera error")
                    exit_code = 1
                    break
                continue
            failed_reads = 0
            captured_monotonic = time.monotonic()
            if lcd is not None or args.usb_rotate or args.usb_mirror:
                frame = orient_frame(
                    frame, args.camera_backend, args.usb_rotate, args.usb_mirror
                )

            image_height, image_width = frame.shape[:2]
            detector.setInputSize((image_width, image_height))
            try:
                _, faces = detector.detect(frame)
            except cv2.error as exc:
                print(f"[ERROR] YuNet 人臉偵測失敗：{exc}", file=sys.stderr)
                if lcd is not None:
                    lcd.show_blank("Recognition error")
                if observation_sink is not None:
                    observation_sink(
                        make_identity_observation(
                            {},
                            face_count=0,
                            observed_monotonic=captured_monotonic,
                            camera_error=True,
                        )
                    )
                exit_code = 1
                break
            face_list = [] if faces is None else list(faces)
            boxes = [tuple(float(value) for value in face[:4]) for face in face_list]
            tracks = tracker.update(boxes)
            frame_scores: dict[int, float] | None = None
            handoff_scored = False
            handoff_person_id: int | None = None

            for face, track in zip(face_list, tracks):
                if track.frames_until_recognition > 0:
                    track.frames_until_recognition -= 1
                    continue
                track.frames_until_recognition = args.recognition_interval - 1
                frame_scores = {}
                try:
                    probe = extract_face_feature(recognizer, frame, face)
                    scores = score_person_feature(probe, registered, recognizer)
                    frame_scores = scores
                    person_id, similarity = classify_person_scores(
                        scores,
                        threshold=args.threshold,
                        ambiguity_margin=AMBIGUITY_MARGIN,
                    )
                    name = registered[person_id].name if person_id is not None else UNKNOWN
                    similarity_for_display = similarity if similarity is not None else -1.0
                    track.smoother.observe(name, similarity_for_display)
                    if handoff_gate is not None and len(face_list) == 1:
                        handoff_scored = True
                        handoff_person_id = person_id
                except (cv2.error, ValueError) as exc:
                    print(f"[WARN] 無法完成一張臉的 SFace 比對：{exc}", file=sys.stderr)
                    if handoff_gate is not None and len(face_list) == 1:
                        handoff_scored = True

            if observation_sink is not None and (
                len(face_list) != 1 or frame_scores is not None
            ):
                observation_sink(
                    make_identity_observation(
                        frame_scores or {},
                        face_count=len(face_list),
                        observed_monotonic=captured_monotonic,
                        threshold=args.threshold,
                        ambiguity_margin=AMBIGUITY_MARGIN,
                    )
                )

            elapsed = max(time.perf_counter() - frame_started, 1e-6)
            instant_fps = 1.0 / elapsed
            fps = instant_fps if fps == 0 else fps * 0.85 + instant_fps * 0.15
            if lcd is not None:
                if len(face_list) == 0:
                    status = "No face"
                    overlays: list[FaceOverlay] = []
                    tracker = FaceTracker()
                elif len(face_list) > 1:
                    status = "Multiple faces"
                    overlays = []
                    tracker = FaceTracker()
                else:
                    track = tracks[0]
                    status = track.smoother.name
                    overlays = [FaceOverlay(boxes[0], status, status != UNKNOWN)]
                if args.camera_backend == "opencv":
                    lcd.show(frame, overlays, status, preserve_aspect=True)
                else:
                    lcd.show(frame, overlays, status)
            elif args.headless:
                if not tracks:
                    status = "No face"
                elif len(tracks) > 1:
                    status = "Multiple faces"
                else:
                    track = tracks[0]
                    status = track.smoother.name
                    if status != UNKNOWN and track.smoother.similarity is not None:
                        status += f" ({track.smoother.similarity:.2f})"
                if status != last_headless_status:
                    print(f"[辨識] {status}", flush=True)
                    last_headless_status = status
            else:
                draw_frame(frame, faces, tracks, camera_name, fps, len(registered))
                cv2.imshow(window_name, frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    break
            if handoff_gate is not None:
                handoff = handoff_gate.observe(
                    face_count=len(face_list),
                    track_id=tracks[0].id if len(tracks) == 1 else None,
                    scored=handoff_scored,
                    person_id=handoff_person_id,
                    now=captured_monotonic,
                )
                if handoff is not None:
                    person = registered.get(handoff.person_id)
                    flow_person_name = person.name if person is not None else None
                    if flow_gpio is not None:
                        assert flow_counter is not None
                        try:
                            baseline = flow_counter.total_pulses()
                            started_at = time.monotonic()
                            flow_idle_timer = FlowIdleTimer(baseline, started_at)
                            if flow_config is not None:
                                flow_completion_timer = FlowIdleTimer(
                                    baseline, started_at, timeout_seconds=7.0
                                )
                                flow_session = FlowSession(baseline, flow_config.pulses_per_liter)
                                if reporter is not None:
                                    record_session = FlowRecordSession(
                                        str(uuid4()), handoff.person_id, baseline,
                                        "estimated" if flow_estimated else "confirmed",
                                    )
                                last_flow_volume = 0.0
                                last_flow_logged_value = 0
                                last_flow_log_at = started_at
                            else:
                                raw_flow_start_pulses = baseline
                        except (OSError, RuntimeError, FlowMeasurementError) as exc:
                            print(f"[ERROR] 流量計讀值失敗：{exc}", file=sys.stderr)
                            flow_fault = True
                    if handoff_sink is not None:
                        handoff_sink(handoff)
                    else:
                        print(f"[辨識完成] people.id={handoff.person_id}", flush=True)
                    if observation_sink is not None:
                        observation_sink(
                            make_identity_observation(
                                {}, face_count=0, observed_monotonic=captured_monotonic
                            )
                        )
                    closing_camera = camera
                    camera = None
                    no_face_timer = None
                    assert closing_camera is not None
                    try:
                        closing_camera.release()
                    except Exception as exc:
                        print(f"[ERROR] 無法釋放攝影機：{exc}", file=sys.stderr)
                        exit_code = 1
                        break
                    tracker = FaceTracker()
                    wake_timer = PirWakeTimer(args.pir_hold_seconds, args.pir_arm_low_seconds)
                    last_idle_screen = None
                    if lcd is not None:
                        if flow_fault:
                            lcd.show_flow_error()
                        elif flow_session is not None:
                            if flow_estimated:
                                lcd.show_flow_volume(0, estimated=True, person_name=flow_person_name)
                            else:
                                lcd.show_flow_volume(0, person_name=flow_person_name)
                            last_flow_display = 0
                            print(f"{volume_log_prefix} 0 mL", flush=True)
                        elif raw_flow_start_pulses is not None:
                            lcd.show_flow_pulses(0, person_name=flow_person_name)
                            last_flow_display = 0
                        else:
                            lcd.show_blank("Waiting for water stop")
            if no_face_timer is not None and camera is not None and no_face_timer.observe(
                len(face_list), captured_monotonic
            ):
                # A PIR wake with no face in view (e.g. someone passing at the side):
                # return to standby and require a fresh PIR trigger before reopening.
                assert handoff_gate is not None
                print(
                    f"[待機] {args.no_face_standby_seconds:g} 秒未偵測到人臉，等待 PIR 重新觸發",
                    flush=True,
                )
                if observation_sink is not None:
                    observation_sink(
                        make_identity_observation(
                            {}, face_count=0, observed_monotonic=captured_monotonic
                        )
                    )
                closing_camera = camera
                camera = None
                no_face_timer = None
                try:
                    closing_camera.release()
                except Exception as exc:
                    print(f"[ERROR] 無法釋放攝影機：{exc}", file=sys.stderr)
                    exit_code = 1
                    break
                tracker = FaceTracker()
                handoff_gate.cancel_candidate()
                wake_timer = PirWakeTimer(args.pir_hold_seconds, args.pir_arm_low_seconds)
                if lcd is not None:
                    lcd.show_standby()
                    last_idle_screen = "standby_drop"
                    if lcd_schedule is not None:
                        lcd_schedule.enter_standby(time.monotonic())
            if camera is not None and args.max_recognition_fps is not None:
                remaining = 1.0 / args.max_recognition_fps - (time.perf_counter() - frame_started)
                if remaining > 0:
                    time.sleep(remaining)
    except KeyboardInterrupt:
        if lcd is not None:
            lcd.show_blank("Stopped")
    except (cv2.error, OSError, ValueError) as exc:
        surface = "LCD 更新" if lcd is not None else "攝影機視窗顯示"
        print(f"[ERROR] {surface}失敗：{exc}", file=sys.stderr)
        exit_code = 1
        if observation_sink is not None:
            observation_sink(
                make_identity_observation(
                    {}, face_count=0, observed_monotonic=time.monotonic(), camera_error=True
                )
            )
    except Exception as exc:
        print(f"[ERROR] 辨識流程失敗：{exc}", file=sys.stderr)
        exit_code = 1
        if lcd is not None:
            try:
                lcd.show_blank("Recognition error")
            except Exception:
                pass
    finally:
        if reporter is not None:
            reporter.stop()
        if previous_resume_handler is not None:
            try:
                signal.signal(signal.SIGUSR1, previous_resume_handler)
            except Exception as exc:
                print(f"[ERROR] 無法還原恢復訊號處理器：{exc}", file=sys.stderr)
                exit_code = 1
        if pir is not None and observation_sink is not None:
            try:
                observation_sink(
                    make_identity_observation(
                        {}, face_count=0, observed_monotonic=time.monotonic(),
                        camera_error=exit_code != 0,
                    )
                )
            except Exception as exc:
                print(f"[ERROR] 無法清除身分觀測：{exc}", file=sys.stderr)
                exit_code = 1
        if camera is not None:
            try:
                camera.release()
            except Exception as exc:
                print(f"[ERROR] 無法釋放攝影機：{exc}", file=sys.stderr)
                exit_code = 1
        if pir is not None:
            try:
                pir.close()
            except Exception as exc:
                print(f"[ERROR] 無法關閉 PIR GPIO：{exc}", file=sys.stderr)
                exit_code = 1
        if flow_counter is not None:
            try:
                flow_counter.close()
            except Exception as exc:
                print(f"[ERROR] 無法關閉流量 GPIO：{exc}", file=sys.stderr)
                exit_code = 1
        if lcd is not None:
            try:
                lcd.close()
            except Exception as exc:
                print(f"[ERROR] 無法關閉 LCD：{exc}", file=sys.stderr)
                exit_code = 1
        if not args.headless and lcd is None:
            try:
                cv2.destroyAllWindows()
            except cv2.error:
                pass

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
