import tempfile
import unittest
from pathlib import Path

import numpy as np

from raspberry_pi.recognition.lcd_display import (
    FaceOverlay,
    LcdDisplay,
    encode_st7789v_rgb565,
    orient_pi_frame,
)


class LcdDisplayTests(unittest.TestCase):
    def test_camera_orientation_is_upright_for_face_detection(self):
        frame = np.repeat(np.arange(6, dtype=np.uint8).reshape(2, 3, 1), 3, axis=2)

        result = orient_pi_frame(frame)

        self.assertEqual(result.shape, (3, 2, 3))
        np.testing.assert_array_equal(result[:, :, 0], [[0, 3], [1, 4], [2, 5]])
        self.assertTrue(result.flags.c_contiguous)

    def test_rgb565_compensates_panel_inversion_and_red_blue_swap(self):
        bgr = np.array([[[0, 0, 255], [0, 255, 0], [255, 0, 0],
                         [255, 255, 255], [0, 0, 0]]], dtype=np.uint8)

        pixels = np.frombuffer(encode_st7789v_rgb565(bgr), dtype="<u2")

        self.assertEqual(pixels.tolist(), [0xFFE0, 0xF81F, 0x07FF, 0x0000, 0xFFFF])

    def test_writer_rejects_wrong_framebuffer_geometry_and_bit_depth(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("320,240\n")
            (root / "bits_per_pixel").write_text("16\n")
            with self.assertRaisesRegex(ValueError, "240x320"):
                LcdDisplay(fb_path=fb, sysfs_path=root)

            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("32\n")
            with self.assertRaisesRegex(ValueError, "16"):
                LcdDisplay(fb_path=fb, sysfs_path=root)

    def test_writer_scales_frame_and_draws_face_label(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            tty = root / "tty7"
            fb.write_bytes(b"")
            tty.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root, tty_path=tty)
            frame = np.zeros((640, 480, 3), dtype=np.uint8)

            display.show(frame, [FaceOverlay((80, 100, 100, 120), "Ada", True)], "Ada")
            display.close()

            data = fb.read_bytes()
            self.assertEqual(len(data), 240 * 320 * 2)
            self.assertEqual(tty.read_bytes(), b"\x1b[?25l")
            pixels = np.frombuffer(data, dtype="<u2").reshape(320, 240)
            self.assertEqual(int(pixels[269, 199]), 0xF81F)  # framebuffer is 180° from physical LCD
            self.assertEqual(int(pixels[50, 40]), 0xFFFF)
            self.assertTrue(np.any(pixels[294:320] == 0))  # upright status text maps to raw framebuffer bottom
            self.assertTrue(np.any(pixels != 0xFFFF))

    def test_blank_status_replaces_previous_frame(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root)
            display.show(np.full((320, 240, 3), 255, dtype=np.uint8), [], "Known")

            display.show_blank("Camera error")
            display.close()

            pixels = np.frombuffer(fb.read_bytes(), dtype="<u2").reshape(320, 240)
            self.assertEqual(int(pixels[200, 100]), 0xFFFF)
            self.assertTrue(np.any(pixels != 0xFFFF))  # error text is visible


if __name__ == "__main__":
    unittest.main()
