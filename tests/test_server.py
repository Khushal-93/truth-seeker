import asyncio
import os
import sys
import types
import unittest
from io import BytesIO
from unittest.mock import patch

# Stub the heavyweight ML import so API error handling can be tested without loading a model.
for name in ("video_deepfake", "video_deepfake.inference"):
    package = types.ModuleType(name)
    package.__path__ = []
    sys.modules[name] = package

predict_module = types.ModuleType("video_deepfake.inference.predict")
predict_module.DeepfakeDetector = type("DeepfakeDetector", (), {})
sys.modules["video_deepfake.inference.predict"] = predict_module

import server
from fastapi import HTTPException
from starlette.datastructures import UploadFile


class FakeDetector:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    def predict(self, _path):
        if self.error:
            raise self.error
        return self.result


class AnalyzeMediaTests(unittest.TestCase):
    def run_upload(self, detector):
        server.detector = detector
        upload = UploadFile(filename="sample.mp4", file=BytesIO(b"video bytes"))
        return asyncio.run(server.analyze_media(upload))

    def test_model_validation_error_keeps_400_status_and_cleans_temp_file(self):
        paths = []
        real_named_tempfile = server.NamedTemporaryFile

        def recording_tempfile(*args, **kwargs):
            temp_file = real_named_tempfile(*args, **kwargs)
            paths.append(temp_file.name)
            return temp_file

        with patch.object(server, "NamedTemporaryFile", side_effect=recording_tempfile):
            with self.assertRaises(HTTPException) as caught:
                self.run_upload(FakeDetector(result={"error": "Unsupported video"}))

        self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(caught.exception.detail, "Unsupported video")
        self.assertEqual(len(paths), 1)
        self.assertFalse(os.path.exists(paths[0]))

    def test_unexpected_error_returns_generic_500_and_cleans_temp_file(self):
        paths = []
        real_named_tempfile = server.NamedTemporaryFile

        def recording_tempfile(*args, **kwargs):
            temp_file = real_named_tempfile(*args, **kwargs)
            paths.append(temp_file.name)
            return temp_file

        with patch.object(server, "NamedTemporaryFile", side_effect=recording_tempfile):
            with self.assertRaises(HTTPException) as caught:
                self.run_upload(FakeDetector(error=RuntimeError("private internal detail")))

        self.assertEqual(caught.exception.status_code, 500)
        self.assertEqual(caught.exception.detail, "Failed to analyze uploaded media.")
        self.assertNotIn("private internal detail", caught.exception.detail)
        self.assertEqual(len(paths), 1)
        self.assertFalse(os.path.exists(paths[0]))

    def test_success_returns_detector_result_and_cleans_temp_file(self):
        expected = {"is_deepfake": False, "confidence": 12.5}
        paths = []
        real_named_tempfile = server.NamedTemporaryFile

        def recording_tempfile(*args, **kwargs):
            temp_file = real_named_tempfile(*args, **kwargs)
            paths.append(temp_file.name)
            return temp_file

        with patch.object(server, "NamedTemporaryFile", side_effect=recording_tempfile):
            result = self.run_upload(FakeDetector(result=expected))

        self.assertEqual(result, expected)
        self.assertEqual(len(paths), 1)
        self.assertFalse(os.path.exists(paths[0]))


if __name__ == "__main__":
    unittest.main()
