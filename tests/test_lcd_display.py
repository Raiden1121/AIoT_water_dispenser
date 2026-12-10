import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from raspberry_pi.recognition.lcd_display import (
    FaceOverlay,
    LcdDisplay,
    encode_st7789v_rgb565,
    orient_pi_frame,
)


class LcdDisplayTests(unittest.TestCase):
    @staticmethod
    def _physical_bgr(framebuffer: bytes) -> np.ndarray:
        packed = np.rot90(np.frombuffer(framebuffer, dtype="<u2").reshape(320, 240), 2)
        return np.stack(
            (
                255 - ((packed >> 11) & 31) * 255 // 31,
                255 - ((packed >> 5) & 63) * 255 // 63,
                255 - (packed & 31) * 255 // 31,
            ), axis=2,
        ).astype(np.uint8)

    def test_completion_qr_decodes_protected_dashboard_url_and_keeps_name(self):
        url = "https://172.20.10.14/dashboard"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root, dashboard_url=url)
            self.assertTrue(display.has_dashboard_qr)
            display.show_flow_completion(83, person_name="Raiden")
            raiden = self._physical_bgr(fb.read_bytes())
            display.show_flow_completion(83, person_name="Maoz")
            maoz = self._physical_bgr(fb.read_bytes())
            display.show_standby_qr()
            standby = self._physical_bgr(fb.read_bytes())
            display.close()

        detector = cv2.QRCodeDetector()
        self.assertEqual(detector.detectAndDecode(raiden)[0], url)
        self.assertEqual(detector.detectAndDecode(standby)[0], url)
        black_y, black_x = np.where(np.all(raiden[140:290] < 64, axis=2))
        self.assertGreaterEqual(int(black_x.max() - black_x.min() + 1), 100)
        self.assertFalse(np.array_equal(raiden[10:50], maoz[10:50]))
        np.testing.assert_array_equal(raiden[140:295], maoz[140:295])

    def test_missing_bad_url_or_encoder_error_keeps_non_qr_display_usable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            for url in (None, "http://172.20.10.14/dashboard", "https://user:secret@172.20.10.14/dashboard"):
                with self.subTest(url=url):
                    display = LcdDisplay(fb_path=fb, sysfs_path=root, dashboard_url=url)
                    self.assertFalse(display.has_dashboard_qr)
                    display.show_flow_completion(83, person_name="Raiden")
                    self.assertEqual(len(fb.read_bytes()), 240 * 320 * 2)
                    display.show_standby_qr()
                    self.assertEqual(len(fb.read_bytes()), 240 * 320 * 2)
                    display.close()
            with patch("raspberry_pi.recognition.lcd_display.cv2.QRCodeEncoder_create", side_effect=RuntimeError("encoder")):
                display = LcdDisplay(fb_path=fb, sysfs_path=root, dashboard_url="https://172.20.10.14/dashboard")
            self.assertFalse(display.has_dashboard_qr)
            display.show_standby_qr()
            display.close()

    def test_uncalibrated_flow_shows_changing_raw_pulses(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root)
            display.show_flow_pulses(0)
            zero = fb.read_bytes()
            display.show_flow_pulses(25, person_name="Chris")
            twenty_five = fb.read_bytes()
            display.show_flow_pulses(25, person_name="Maoz")
            maoz = fb.read_bytes()
            display.close()
        self.assertEqual(len(zero), 240 * 320 * 2)
        self.assertEqual(len(twenty_five), len(zero))
        self.assertNotEqual(zero, twenty_five)
        self.assertNotEqual(twenty_five, maoz)
        for bad in (-1, True, 1.5):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                display.show_flow_pulses(bad)

    def test_flow_volume_asset_and_live_value_use_full_framebuffer(self):
        asset = Path(__file__).resolve().parents[1] / "raspberry_pi/recognition/assets/flow_240x320.png"
        image = cv2.imread(str(asset), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        self.assertEqual(image.shape, (320, 240, 3))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root)
            display.show_flow_volume(0)
            zero = fb.read_bytes()
            display.show_flow_volume(50)
            fifty = fb.read_bytes()
            display.show_flow_volume(50, estimated=True)
            estimated_fifty = fb.read_bytes()
            display.show_flow_error()
            error = fb.read_bytes()
            display.close()
        self.assertEqual(len(zero), 240 * 320 * 2)
        self.assertEqual(len(fifty), len(zero))
        self.assertEqual(len(error), len(zero))
        self.assertEqual(len(estimated_fifty), len(zero))
        self.assertNotEqual(zero, fifty)
        self.assertEqual(estimated_fifty, fifty)
        self.assertNotEqual(error, fifty)
        for bad in (-1, float("nan"), float("inf")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                display.show_flow_volume(bad)

    def test_flow_frame_shows_current_name_without_changing_volume_region(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root)

            frames = []
            for name in ("Raiden", "Maoz", None, "W" * 90):
                display.show_flow_volume(83, estimated=True, person_name=name)
                frames.append(np.rot90(np.frombuffer(fb.read_bytes(), dtype="<u2").reshape(320, 240), 2))
            display.close()

        raiden, maoz, unknown, long_name = frames
        self.assertFalse(np.array_equal(raiden[128:166, 16:224], maoz[128:166, 16:224]))
        self.assertFalse(np.array_equal(raiden[128:166, 16:224], unknown[128:166, 16:224]))
        np.testing.assert_array_equal(raiden[220:278], maoz[220:278])
        np.testing.assert_array_equal(long_name[128:166, :12], unknown[128:166, :12])
        np.testing.assert_array_equal(long_name[128:166, 228:], unknown[128:166, 228:])
        self.assertFalse(np.array_equal(long_name[128:166, 16:224], unknown[128:166, 16:224]))

    def test_estimated_flow_background_title_is_plain_volume(self):
        asset = Path(__file__).resolve().parents[1] / "raspberry_pi/recognition/assets/flow_estimated_240x320.svg"
        text = asset.read_text()
        self.assertIn(">裝水量</text>", text)
        self.assertNotIn("估計裝水量", text)

    def test_standby_asset_has_white_background_logo_and_readable_text_regions(self):
        asset = Path(__file__).resolve().parents[1] / "raspberry_pi/recognition/assets/standby_240x320.png"
        frame = cv2.imread(str(asset), cv2.IMREAD_COLOR)

        self.assertIsNotNone(frame)
        self.assertEqual(frame.shape, (320, 240, 3))
        for y, x in ((0, 0), (0, 239), (319, 0), (319, 239)):
            np.testing.assert_array_equal(frame[y, x], [255, 255, 255])
        self.assertTrue(np.any(frame[45:205, 55:185, 0] < 200))  # droplet
        self.assertTrue(np.any(frame[208:265, 20:220] < 50))  # 小水滴
        self.assertTrue(np.any(frame[264:293, 10:230] < 50))  # English name
        self.assertTrue(np.any(frame[291:317, 20:220] < 50))  # STANDBY / 待機中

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

    def test_standby_writes_full_screen_using_existing_orientation_and_color(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root)

            display.show_standby()
            display.close()

            raw = fb.read_bytes()
            self.assertEqual(len(raw), 240 * 320 * 2)
            pixels = np.frombuffer(raw, dtype="<u2").reshape(320, 240)
            self.assertEqual(int(pixels[0, 0]), 0)  # physical bottom-right white
            self.assertEqual(int(pixels[319, 239]), 0)  # physical top-left white
            self.assertNotEqual(int(pixels[319 - 53, 239 - 119]), 0)  # blue droplet tip

    def test_usb_preview_letterboxes_full_frame_and_maps_face_box(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")
            display = LcdDisplay(fb_path=fb, sysfs_path=root)
            frame = np.full((480, 640, 3), 255, dtype=np.uint8)

            display.show(frame, [FaceOverlay((80, 100, 100, 120), "Ada", True)],
                         "Ada", preserve_aspect=True)
            display.close()

            pixels = np.frombuffer(fb.read_bytes(), dtype="<u2").reshape(320, 240)
            self.assertEqual(int(pixels[319 - 35, 239 - 120]), 0xFFFF)  # top letterbox
            self.assertEqual(int(pixels[319 - 180, 239 - 120]), 0x0000)  # image center
            self.assertEqual(int(pixels[319 - 108, 239 - 30]), 0xF81F)  # mapped green box

    def test_standby_asset_missing_or_wrong_size_reports_clear_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fb = root / "fb0"
            fb.write_bytes(b"")
            (root / "name").write_text("fb_st7789v\n")
            (root / "virtual_size").write_text("240,320\n")
            (root / "bits_per_pixel").write_text("16\n")

            display = LcdDisplay(fb_path=fb, sysfs_path=root, standby_asset_path=root / "missing.png")
            with self.assertRaises(FileNotFoundError):
                display.show_standby()
            display.close()

            wrong_size = root / "wrong.png"
            self.assertTrue(cv2.imwrite(str(wrong_size), np.zeros((10, 10, 3), dtype=np.uint8)))
            display = LcdDisplay(fb_path=fb, sysfs_path=root, standby_asset_path=wrong_size)
            with self.assertRaisesRegex(ValueError, "240x320"):
                display.show_standby()
            display.close()
            self.assertEqual(fb.read_bytes(), b"")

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
