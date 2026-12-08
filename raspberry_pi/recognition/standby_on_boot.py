"""Write the existing standby card once when the Pi LCD framebuffer is ready."""
from __future__ import annotations

from pathlib import Path
import sys
import time

if __package__:
    from .lcd_display import LcdDisplay
else:  # Support ``python standby_on_boot.py`` in the Pi deployment directory.
    from lcd_display import LcdDisplay


def show_standby_when_ready(
    fb_path: str | Path = "/dev/fb0",
    sysfs_path: str | Path = "/sys/class/graphics/fb0",
    timeout_seconds: float = 30.0,
    poll_seconds: float = 0.1,
) -> None:
    """Wait for the framebuffer files, then render using the existing LCD driver."""
    framebuffer = Path(fb_path)
    sysfs = Path(sysfs_path)
    required = (
        framebuffer,
        sysfs / "name",
        sysfs / "virtual_size",
        sysfs / "bits_per_pixel",
    )
    deadline = time.monotonic() + timeout_seconds
    while not all(path.exists() for path in required):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"LCD framebuffer {framebuffer} 未在 {timeout_seconds:g} 秒內就緒")
        time.sleep(min(poll_seconds, remaining))

    with LcdDisplay(fb_path=framebuffer, sysfs_path=sysfs) as display:
        display.show_standby()


def main() -> int:
    try:
        show_standby_when_ready()
    except Exception as exc:
        print(f"開機待機畫面失敗：{exc}", file=sys.stderr)
        return 1
    print("開機待機畫面已寫入 LCD")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
