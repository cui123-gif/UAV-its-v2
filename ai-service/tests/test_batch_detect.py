import io

import cv2
import numpy as np
from fastapi.testclient import TestClient

import app as service


def test_batch_detect_runs_dynamic_model_once_for_two_frames(monkeypatch):
    monkeypatch.setattr(service, "INPUT_SIZE", 640)
    monkeypatch.setattr(service, "CLASSES", service.ROAD_CLASSES)
    class FakeSession:
        def __init__(self):
            self.calls = 0

        def run(self, _outputs, feed):
            self.calls += 1
            assert feed["images"].shape == (2, 3, 640, 640)
            return [np.zeros((2, 8, 1), dtype=np.float32)]

    session = FakeSession()
    monkeypatch.setattr(service, "_session", session)
    monkeypatch.setattr(service, "_model_info", {"input": "images", "input_shape": ["batch", 3, 640, 640]})
    data = cv2.imencode(".jpg", np.zeros((32, 48, 3), dtype=np.uint8))[1].tobytes()
    response = TestClient(service.app).post("/detect-batch", files=[
        ("files", ("a.jpg", io.BytesIO(data), "image/jpeg")),
        ("files", ("b.jpg", io.BytesIO(data), "image/jpeg")),
    ])
    assert response.status_code == 200
    assert len(response.json()["results"]) == 2
    assert session.calls == 1


def test_batch_detect_falls_back_to_sequential_calls_for_static_model(monkeypatch):
    monkeypatch.setattr(service, "INPUT_SIZE", 640)
    monkeypatch.setattr(service, "CLASSES", service.ROAD_CLASSES)
    class FakeSession:
        calls = 0
        def run(self, _outputs, feed):
            self.calls += 1
            assert feed["images"].shape[0] == 1
            return [np.zeros((1, 8, 1), dtype=np.float32)]

    session = FakeSession()
    monkeypatch.setattr(service, "_session", session)
    monkeypatch.setattr(service, "_model_info", {"input": "images", "input_shape": [1, 3, 640, 640]})
    data = cv2.imencode(".jpg", np.zeros((32, 48, 3), dtype=np.uint8))[1].tobytes()
    response = TestClient(service.app).post("/detect-batch", files=[
        ("files", ("a.jpg", io.BytesIO(data), "image/jpeg")),
        ("files", ("b.jpg", io.BytesIO(data), "image/jpeg")),
    ])
    assert response.status_code == 200
    assert session.calls == 2
