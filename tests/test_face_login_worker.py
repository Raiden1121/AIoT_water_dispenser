import unittest

import cv2
import numpy as np

from raspberry_pi.recognition.face_store import RegisteredPerson
from raspberry_pi.recognition.face_login_worker import recognize_jpeg


class FakeDetector:
    def __init__(self, count):
        self.count = count
        self.size = None

    def setInputSize(self, size):
        self.size = size

    def detect(self, _image):
        if self.count == 0:
            return None, None
        return None, np.zeros((self.count, 15), dtype=np.float32)


class FakeRecognizer:
    def alignCrop(self, image, _face):
        return image

    def feature(self, _aligned):
        return np.ones((1, 128), dtype=np.float32)

    def match(self, _probe, sample, _metric):
        return float(sample[0, 0])


def jpeg(width=120, height=120):
    ok, encoded = cv2.imencode('.jpg', np.zeros((height, width, 3), dtype=np.uint8))
    assert ok
    return encoded.tobytes()


def registered():
    return {
        1: RegisteredPerson(1, 'Raiden', (np.full((1, 128), 0.2, dtype=np.float32),)),
        7: RegisteredPerson(7, 'Chris', (np.full((1, 128), 0.8, dtype=np.float32),)),
    }


class FaceLoginWorkerTests(unittest.TestCase):
    def test_returns_stable_person_id_for_one_known_face(self):
        detector = FakeDetector(1)
        result = recognize_jpeg(jpeg(), detector, FakeRecognizer(), registered())
        self.assertEqual(result, {'person_id': 7, 'reason': 'matched'})
        self.assertEqual(detector.size, (120, 120))

    def test_rejects_zero_and_multiple_faces(self):
        for count, reason in ((0, 'no_face'), (2, 'multiple_faces')):
            with self.subTest(count=count):
                result = recognize_jpeg(jpeg(), FakeDetector(count), FakeRecognizer(), registered())
                self.assertEqual(result, {'person_id': None, 'reason': reason})

    def test_rejects_invalid_or_huge_jpeg(self):
        with self.assertRaises(ValueError):
            recognize_jpeg(b'bad', FakeDetector(1), FakeRecognizer(), registered())
        with self.assertRaises(ValueError):
            recognize_jpeg(jpeg(1500, 1000), FakeDetector(1), FakeRecognizer(), registered())


if __name__ == '__main__':
    unittest.main()
