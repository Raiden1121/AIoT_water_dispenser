"""Live local YuNet + SFace recognition from a webcam."""
from __future__ import annotations

import argparse
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field
import math
from pathlib import Path
import sys
import time

import cv2
import numpy as np

if __package__:
    from .face_photo_utils import DB_PATH, load_models
    from .face_store import RegisteredPerson, load_registered_people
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
    parser = argparse.ArgumentParser(description="使用 Mac 或 USB 攝影機即時辨識已註冊人臉")
    parser.add_argument("--camera", type=int, default=0, help="攝影機 index，預設 0")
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
    args = parser.parse_args(argv)
    if not -1.0 <= args.threshold <= 1.0:
        parser.error("--threshold 必須介於 -1 與 1")
    if not 0.0 <= args.detect_threshold <= 1.0:
        parser.error("--detect-threshold 必須介於 0 與 1")
    if args.width < 1 or args.height < 1:
        parser.error("--width 和 --height 必須大於 0")
    if args.recognition_interval < 1:
        parser.error("--recognition-interval 必須大於 0")
    return args


def open_camera(camera_index: int, width: int, height: int) -> tuple[cv2.VideoCapture, str]:
    is_macos = sys.platform == "darwin"
    backend = cv2.CAP_AVFOUNDATION if is_macos else cv2.CAP_ANY
    camera = cv2.VideoCapture(camera_index, backend)
    if not camera.isOpened():
        camera.release()
        message = f"無法開啟攝影機 index={camera_index}。請確認攝影機已連接且沒有被其他程式占用。"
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
) -> int:
    """Run the existing GUI CLI and optionally publish fail-closed frame observations.

    ``observation_sink`` is called synchronously and must be non-blocking. The future
    camera worker can use the same ``IdentityObservation`` contract without exposing
    names as identity keys.
    """
    args = parse_args(argv)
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

    try:
        camera, camera_name = open_camera(args.camera, args.width, args.height)
    except (RuntimeError, cv2.error) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    tracker = FaceTracker()
    window_name = "YuNet + SFace Live Recognition"
    fps = 0.0
    failed_reads = 0
    exit_code = 0
    print(
        f"已載入 {len(registered)} 位使用者、"
        f"{sum(len(person.features) for person in registered.values())} 筆人臉特徵"
    )

    try:
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        while True:
            frame_started = time.perf_counter()
            ok, frame = camera.read()
            if not ok or frame is None:
                failed_reads += 1
                if observation_sink is not None:
                    observation_sink(
                        make_identity_observation(
                            {}, face_count=0, observed_monotonic=time.monotonic(), camera_error=True
                        )
                    )
                if failed_reads >= 5:
                    print("[ERROR] 無法從攝影機讀取影格；請確認攝影機連線與權限。", file=sys.stderr)
                    exit_code = 1
                    break
                continue
            failed_reads = 0
            captured_monotonic = time.monotonic()

            image_height, image_width = frame.shape[:2]
            detector.setInputSize((image_width, image_height))
            try:
                _, faces = detector.detect(frame)
            except cv2.error as exc:
                print(f"[ERROR] YuNet 人臉偵測失敗：{exc}", file=sys.stderr)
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
                except (cv2.error, ValueError) as exc:
                    print(f"[WARN] 無法完成一張臉的 SFace 比對：{exc}", file=sys.stderr)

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
            draw_frame(frame, faces, tracks, camera_name, fps, len(registered))
            cv2.imshow(window_name, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
    except cv2.error as exc:
        print(f"[ERROR] 無法顯示攝影機視窗：{exc}", file=sys.stderr)
        return 1
    finally:
        camera.release()
        try:
            cv2.destroyAllWindows()
        except cv2.error:
            pass

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
