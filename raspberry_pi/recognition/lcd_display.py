"""Display the Pi recognition feed on the tested 240x320 SPI framebuffer."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from collections.abc import Sequence
import math
from urllib.parse import urlsplit

import cv2
import numpy as np


LCD_WIDTH = 240
LCD_HEIGHT = 320


@dataclass(frozen=True, slots=True)
class FaceOverlay:
    box: tuple[float, float, float, float]
    name: str
    known: bool


def orient_pi_frame(frame_bgr: np.ndarray) -> np.ndarray:
    """Present upright faces to YuNet for this Pi Cam mount and LCD."""
    return np.ascontiguousarray(np.flipud(np.rot90(frame_bgr, 1)))


def encode_st7789v_rgb565(frame_bgr: np.ndarray) -> bytes:
    """Compensate the tested panel's inversion and red/blue swap."""
    if frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3 or frame_bgr.dtype != np.uint8:
        raise ValueError("LCD 影格必須是 uint8 BGR 三通道")
    red = (255 - frame_bgr[:, :, 0]).astype(np.uint16)
    green = (255 - frame_bgr[:, :, 1]).astype(np.uint16)
    blue = (255 - frame_bgr[:, :, 2]).astype(np.uint16)
    pixels = ((red >> 3) << 11) | ((green >> 2) << 5) | (blue >> 3)
    return pixels.astype("<u2").tobytes()


def _draw_flow_person_name(view: np.ndarray, person_name: str | None, baseline: int) -> None:
    """Draw a readable Latin face-database name within the LCD text area."""
    label = person_name.strip() if isinstance(person_name, str) else ""
    if not label or not label.isascii() or not label.isprintable():
        label = "Unknown"
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.75
    while cv2.getTextSize(label, font, scale, 2)[0][0] > 216 and scale > 0.45:
        scale = max(0.45, scale * 0.9)
    if cv2.getTextSize(label, font, scale, 2)[0][0] > 216:
        while label and cv2.getTextSize(label + "...", font, scale, 2)[0][0] > 216:
            label = label[:-1]
        label = label.rstrip() + "..."
    width = cv2.getTextSize(label, font, scale, 2)[0][0]
    cv2.putText(view, label, ((LCD_WIDTH - width) // 2, baseline),
                font, scale, (229, 142, 22), 2, cv2.LINE_AA)


def _dashboard_qr(url: str | None) -> np.ndarray | None:
    """Build a monochrome QR with its required quiet zone, or disable it safely."""
    if not isinstance(url, str) or url != url.strip():
        return None
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https" or not parsed.hostname or parsed.path != "/dashboard"
            or parsed.username or parsed.password or parsed.query or parsed.fragment
        ):
            return None
        params = cv2.QRCodeEncoder_Params()
        params.correction_level = cv2.QRCodeEncoder_CORRECT_LEVEL_M
        modules = cv2.QRCodeEncoder_create(params).encode(url)
        if modules.ndim != 2 or modules.shape[0] != modules.shape[1]:
            return None
        dark_y, dark_x = np.where(modules < 128)
        if not len(dark_x):
            return None
        quiet_zone = min(
            int(dark_x.min()), int(dark_y.min()),
            modules.shape[0] - 1 - int(dark_x.max()),
            modules.shape[0] - 1 - int(dark_y.max()),
        )
        missing_border = max(0, 4 - quiet_zone)
        if missing_border:
            modules = cv2.copyMakeBorder(
                modules, missing_border, missing_border, missing_border, missing_border,
                cv2.BORDER_CONSTANT, value=255,
            )
        pixels_per_module = 148 // modules.shape[0]
        if pixels_per_module < 2:
            return None
        size = modules.shape[0] * pixels_per_module
        return cv2.cvtColor(cv2.resize(modules, (size, size), interpolation=cv2.INTER_NEAREST), cv2.COLOR_GRAY2BGR)
    except (cv2.error, RuntimeError, ValueError, AttributeError):
        return None


class LcdDisplay:
    """One owner of the known fb_st7789v RGB565 framebuffer."""

    def __init__(
        self,
        *,
        fb_path: str | Path = "/dev/fb0",
        sysfs_path: str | Path = "/sys/class/graphics/fb0",
        tty_path: str | Path = "/dev/tty7",
        standby_asset_path: str | Path | None = None,
        flow_asset_path: str | Path | None = None,
        estimated_flow_asset_path: str | Path | None = None,
        dashboard_url: str | None = None,
    ) -> None:
        sysfs = Path(sysfs_path)
        name = (sysfs / "name").read_text().strip()
        size = (sysfs / "virtual_size").read_text().strip()
        bits = (sysfs / "bits_per_pixel").read_text().strip()
        if name != "fb_st7789v":
            raise ValueError(f"LCD 驅動應為 fb_st7789v，目前是 {name}")
        if size != "240,320":
            raise ValueError(f"LCD 尺寸應為 240x320，目前是 {size}")
        if bits != "16":
            raise ValueError(f"LCD 像素格式應為 16 bpp，目前是 {bits}")
        self._standby_asset_path = (
            Path(standby_asset_path)
            if standby_asset_path is not None
            else Path(__file__).resolve().parent / "assets" / "standby_240x320.png"
        )
        self._standby_bytes: bytes | None = None
        self._flow_asset_path = (
            Path(flow_asset_path)
            if flow_asset_path is not None
            else Path(__file__).resolve().parent / "assets" / "flow_240x320.png"
        )
        self._flow_background: np.ndarray | None = None
        self._estimated_flow_asset_path = (
            Path(estimated_flow_asset_path)
            if estimated_flow_asset_path is not None
            else Path(__file__).resolve().parent / "assets" / "flow_estimated_240x320.png"
        )
        self._estimated_flow_background: np.ndarray | None = None
        self._complete_asset_path = Path(__file__).resolve().parent / "assets" / "flow_complete_240x320.png"
        self._standby_qr_asset_path = Path(__file__).resolve().parent / "assets" / "standby_qr_240x320.png"
        self._complete_background: np.ndarray | None = None
        self._standby_qr_background: np.ndarray | None = None
        self._dashboard_qr = _dashboard_qr(dashboard_url)
        self._fb = open(fb_path, "wb", buffering=0)
        try:
            with open(tty_path, "wb", buffering=0) as tty:
                tty.write(b"\x1b[?25l")
        except OSError:
            pass  # The framebuffer still works without access to the console cursor.

    def show(
        self,
        frame_bgr: np.ndarray,
        faces: Sequence[FaceOverlay],
        status: str,
        *,
        preserve_aspect: bool = False,
    ) -> None:
        if frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3 or frame_bgr.dtype != np.uint8:
            raise ValueError("LCD 影格必須是 uint8 BGR 三通道")
        height, width = frame_bgr.shape[:2]
        if width == 0 or height == 0:
            raise ValueError("LCD 影格尺寸不可為零")
        if preserve_aspect:
            scale = min(LCD_WIDTH / width, LCD_HEIGHT / height)
            scaled_width = max(1, round(width * scale))
            scaled_height = max(1, round(height * scale))
            offset_x = (LCD_WIDTH - scaled_width) // 2
            offset_y = (LCD_HEIGHT - scaled_height) // 2
            view = np.zeros((LCD_HEIGHT, LCD_WIDTH, 3), dtype=np.uint8)
            view[offset_y:offset_y + scaled_height, offset_x:offset_x + scaled_width] = (
                cv2.resize(frame_bgr, (scaled_width, scaled_height), interpolation=cv2.INTER_AREA)
            )
        else:
            view = cv2.resize(frame_bgr, (LCD_WIDTH, LCD_HEIGHT), interpolation=cv2.INTER_AREA)
            scaled_width, scaled_height = LCD_WIDTH, LCD_HEIGHT
            offset_x = offset_y = 0
        scale_x = scaled_width / width
        scale_y = scaled_height / height

        for face in faces:
            x, y, box_width, box_height = face.box
            x1 = max(0, min(LCD_WIDTH - 1, round(offset_x + x * scale_x)))
            y1 = max(0, min(LCD_HEIGHT - 1, round(offset_y + y * scale_y)))
            x2 = max(x1 + 1, min(LCD_WIDTH - 1, round(offset_x + (x + box_width) * scale_x)))
            y2 = max(y1 + 1, min(LCD_HEIGHT - 1, round(offset_y + (y + box_height) * scale_y)))
            color = (0, 255, 0) if face.known else (0, 0, 255)
            cv2.rectangle(view, (x1, y1), (x2, y2), color, 2)
            label_y = max(35, y1 - 5)
            cv2.putText(view, face.name, (x1, label_y), cv2.FONT_HERSHEY_SIMPLEX,
                        0.5, color, 2, cv2.LINE_AA)

        cv2.rectangle(view, (0, 0), (LCD_WIDTH - 1, 25), (0, 0, 0), -1)
        cv2.putText(view, status, (6, 18), cv2.FONT_HERSHEY_SIMPLEX,
                    0.48, (255, 255, 255), 1, cv2.LINE_AA)
        # This panel scans the raw framebuffer 180° from its physical upright view.
        # Rotate only after drawing, so YuNet sees upright faces and labels read upright.
        self._fb.seek(0)
        written = self._fb.write(encode_st7789v_rgb565(cv2.rotate(view, cv2.ROTATE_180)))
        if written != LCD_WIDTH * LCD_HEIGHT * 2:
            raise OSError(f"LCD 影格寫入不足：{written} bytes")

    def show_blank(self, status: str) -> None:
        self.show(np.zeros((LCD_HEIGHT, LCD_WIDTH, 3), dtype=np.uint8), [], status)

    def show_standby(self) -> None:
        """Show the static PIR standby card without requiring fonts on the Pi."""
        if self._standby_bytes is None:
            if not self._standby_asset_path.is_file():
                raise FileNotFoundError(f"找不到 LCD 待機圖：{self._standby_asset_path}")
            frame = cv2.imread(str(self._standby_asset_path), cv2.IMREAD_COLOR)
            if frame is None:
                raise ValueError(f"無法讀取 LCD 待機圖：{self._standby_asset_path}")
            if frame.shape != (LCD_HEIGHT, LCD_WIDTH, 3):
                raise ValueError(
                    f"LCD 待機圖必須是 240x320，目前是 {frame.shape[1]}x{frame.shape[0]}"
                )
            self._standby_bytes = encode_st7789v_rgb565(
                cv2.rotate(frame, cv2.ROTATE_180)
            )
        self._fb.seek(0)
        written = self._fb.write(self._standby_bytes)
        if written != LCD_WIDTH * LCD_HEIGHT * 2:
            raise OSError(f"LCD 待機圖寫入不足：{written} bytes")

    @property
    def has_dashboard_qr(self) -> bool:
        return self._dashboard_qr is not None

    @staticmethod
    def _read_background(path: Path) -> np.ndarray:
        if not path.is_file():
            raise FileNotFoundError(f"找不到 LCD 畫面：{path}")
        frame = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if frame is None or frame.shape != (LCD_HEIGHT, LCD_WIDTH, 3):
            raise ValueError(f"LCD 畫面必須是 240x320：{path}")
        return frame

    def _write_card(self, view: np.ndarray) -> None:
        self._fb.seek(0)
        written = self._fb.write(encode_st7789v_rgb565(cv2.rotate(view, cv2.ROTATE_180)))
        if written != LCD_WIDTH * LCD_HEIGHT * 2:
            raise OSError(f"LCD 畫面寫入不足：{written} bytes")

    def show_flow_completion(self, volume_ml: float, *, person_name: str | None = None) -> None:
        """Show the completed person's volume and a generic website QR if available."""
        if (
            isinstance(volume_ml, bool) or not isinstance(volume_ml, (int, float))
            or not math.isfinite(volume_ml) or volume_ml < 0
        ):
            raise ValueError("裝水量必須是非負有限數值")
        if self._complete_background is None:
            self._complete_background = self._read_background(self._complete_asset_path)
        view = self._complete_background.copy()
        _draw_flow_person_name(view, person_name, 37)
        label = f"{round(volume_ml)} mL"
        scale = 0.95
        while cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0] > 125:
            scale *= 0.9
        cv2.putText(view, label, (108, 79), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, (74, 66, 28), 2, cv2.LINE_AA)
        if self._dashboard_qr is not None:
            size = self._dashboard_qr.shape[0]
            left = (LCD_WIDTH - size) // 2
            view[140:140 + size, left:left + size] = self._dashboard_qr
        else:
            cv2.rectangle(view, (0, 96), (239, 319), (255, 255, 255), -1)
            cv2.putText(view, "QR unavailable", (28, 190), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (74, 66, 28), 1, cv2.LINE_AA)
        self._write_card(view)

    def show_standby_qr(self) -> None:
        """Show the website QR without carrying any previous person's details."""
        if self._dashboard_qr is None:
            self.show_standby()
            return
        if self._standby_qr_background is None:
            self._standby_qr_background = self._read_background(self._standby_qr_asset_path)
        view = self._standby_qr_background.copy()
        size = self._dashboard_qr.shape[0]
        left = (LCD_WIDTH - size) // 2
        view[100:100 + size, left:left + size] = self._dashboard_qr
        self._write_card(view)

    def show_flow_volume(
        self, volume_ml: float, *, estimated: bool = False, person_name: str | None = None,
    ) -> None:
        """Draw the current person's name and measured volume on the flow card."""
        if (
            isinstance(volume_ml, bool)
            or not isinstance(volume_ml, (int, float))
            or not math.isfinite(volume_ml)
            or volume_ml < 0
        ):
            raise ValueError("裝水量必須是非負有限數值")
        asset_path = self._estimated_flow_asset_path if estimated else self._flow_asset_path
        background = self._estimated_flow_background if estimated else self._flow_background
        if background is None:
            if not asset_path.is_file():
                raise FileNotFoundError(f"找不到流量畫面：{asset_path}")
            background = cv2.imread(str(asset_path), cv2.IMREAD_COLOR)
            if background is None or background.shape != (LCD_HEIGHT, LCD_WIDTH, 3):
                raise ValueError("流量畫面必須是 240x320 BGR 圖")
            if estimated:
                self._estimated_flow_background = background
            else:
                self._flow_background = background
        view = background.copy()
        _draw_flow_person_name(view, person_name, 155)
        label = f"{round(volume_ml)} mL"
        scale = 1.25
        while cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0] > 216:
            scale *= 0.9
        text_width = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0]
        cv2.putText(view, label, ((LCD_WIDTH - text_width) // 2, 260),
                    cv2.FONT_HERSHEY_SIMPLEX, scale, (74, 66, 28), 2, cv2.LINE_AA)
        self._fb.seek(0)
        written = self._fb.write(encode_st7789v_rgb565(cv2.rotate(view, cv2.ROTATE_180)))
        if written != LCD_WIDTH * LCD_HEIGHT * 2:
            raise OSError(f"LCD 流量畫面寫入不足：{written} bytes")

    def show_flow_pulses(self, pulse_count: int, *, person_name: str | None = None) -> None:
        """Show a raw session count without presenting it as calibrated volume."""
        if isinstance(pulse_count, bool) or not isinstance(pulse_count, int) or pulse_count < 0:
            raise ValueError("流量脈波數必須是非負整數")
        view = np.full((LCD_HEIGHT, LCD_WIDTH, 3), 255, dtype=np.uint8)
        cv2.putText(view, "FLOW SENSOR", (19, 75), cv2.FONT_HERSHEY_SIMPLEX,
                    0.73, (74, 66, 28), 2, cv2.LINE_AA)
        cv2.putText(view, "NOT CALIBRATED", (21, 115), cv2.FONT_HERSHEY_SIMPLEX,
                    0.48, (74, 66, 28), 1, cv2.LINE_AA)
        _draw_flow_person_name(view, person_name, 145)
        cv2.putText(view, "PULSES", (67, 175), cv2.FONT_HERSHEY_SIMPLEX,
                    0.63, (74, 66, 28), 2, cv2.LINE_AA)
        label = str(pulse_count)
        scale = 1.5
        while cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0] > 216:
            scale *= 0.9
        text_width = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0][0]
        cv2.putText(view, label, ((LCD_WIDTH - text_width) // 2, 245),
                    cv2.FONT_HERSHEY_SIMPLEX, scale, (74, 66, 28), 2, cv2.LINE_AA)
        self._fb.seek(0)
        written = self._fb.write(encode_st7789v_rgb565(cv2.rotate(view, cv2.ROTATE_180)))
        if written != LCD_WIDTH * LCD_HEIGHT * 2:
            raise OSError(f"LCD 脈波畫面寫入不足：{written} bytes")

    def show_flow_error(self, message: str = "Flow error") -> None:
        """Replace the previous numeric frame when measurement is invalid."""
        self.show_blank(message)

    def close(self) -> None:
        self._fb.close()

    def __enter__(self) -> LcdDisplay:
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.close()
