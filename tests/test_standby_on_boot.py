"""Boot-time standby rendering against a fake framebuffer filesystem."""

import contextlib
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from raspberry_pi.recognition.standby_on_boot import main, show_standby_when_ready


def create_framebuffer(root: Path, *, size: str = "240,320") -> None:
    (root / "fb0").write_bytes(b"")
    (root / "name").write_text("fb_st7789v\n")
    (root / "virtual_size").write_text(size + "\n")
    (root / "bits_per_pixel").write_text("16\n")


class BootStandbyTests(unittest.TestCase):
    def test_ready_framebuffer_receives_complete_standby_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            create_framebuffer(root)

            show_standby_when_ready(fb_path=root / "fb0", sysfs_path=root, timeout_seconds=0)

            data = (root / "fb0").read_bytes()
            self.assertEqual(len(data), 240 * 320 * 2)
            self.assertEqual(data[:2], b"\x00\x00")
            self.assertNotEqual(data[100_000:100_100], b"\x00" * 100)

    def test_waits_for_framebuffer_that_appears_after_start(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            timer = threading.Timer(0.05, create_framebuffer, args=(root,))
            timer.start()
            try:
                show_standby_when_ready(
                    fb_path=root / "fb0", sysfs_path=root,
                    timeout_seconds=1, poll_seconds=0.01,
                )
            finally:
                timer.join()

            self.assertEqual((root / "fb0").stat().st_size, 240 * 320 * 2)

    def test_missing_framebuffer_times_out(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            with self.assertRaisesRegex(TimeoutError, "fb0"):
                show_standby_when_ready(
                    fb_path=root / "fb0", sysfs_path=root,
                    timeout_seconds=0.02, poll_seconds=0.005,
                )

    def test_invalid_framebuffer_is_reported_without_waiting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            create_framebuffer(root, size="320,240")

            with self.assertRaisesRegex(ValueError, "240x320"):
                show_standby_when_ready(
                    fb_path=root / "fb0", sysfs_path=root,
                    timeout_seconds=0, poll_seconds=0.01,
                )

    def test_cli_returns_failure_and_prints_error(self):
        stderr = io.StringIO()
        with patch(
            "raspberry_pi.recognition.standby_on_boot.show_standby_when_ready",
            side_effect=TimeoutError("/dev/fb0 was not ready"),
        ), contextlib.redirect_stderr(stderr):
            result = main()

        self.assertEqual(result, 1)
        self.assertIn("/dev/fb0 was not ready", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
