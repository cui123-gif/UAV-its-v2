import hashlib
import io
import json
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

import app as service
from external_models import load_optional_models, merge_detections


class FakeInput:
    name = "images"
    shape = [1, 3, 640, 640]


class FakeMeta:
    custom_metadata_map = {"names": "{0: 'pothole'}", "imgsz": "[640, 640]"}


class FakeSession:
    def __init__(self, *_args, **_kwargs):
        self.calls = 0

    def get_inputs(self):
        return [FakeInput()]

    def get_modelmeta(self):
        return FakeMeta()

    def run(self, _outputs, feed):
        self.calls += 1
        assert feed["images"].shape[0] == 1
        output = np.zeros((1, 5, 1), dtype=np.float32)
        output[0, :, 0] = [320, 320, 100, 100, 0.9]
        return [output]


class PrimarySession(FakeSession):
    def get_providers(self):
        return ["CPUExecutionProvider"]

    def run(self, _outputs, feed):
        output = np.zeros((1, 8, 1), dtype=np.float32)
        output[0, :4, 0] = [320, 320, 100, 100]
        output[0, 7, 0] = 0.9
        return [output]


class DynamicSession(FakeSession):
    def get_inputs(self):
        item = FakeInput()
        item.shape = ["batch", 3, 640, 640]
        return [item]

    def run(self, _outputs, feed):
        self.calls += 1
        batch = feed["images"].shape[0]
        output = np.zeros((batch, 5, 1), dtype=np.float32)
        output[:, :, 0] = [320, 320, 100, 100, 0.9]
        return [output]


class WrongOutputSession(FakeSession):
    def run(self, _outputs, _feed):
        return [np.zeros((1, 6, 1), dtype=np.float32)]


def _manifest(tmp_path, *, digest=None, mapped="pothole", names=None):
    weight = tmp_path / "special.onnx"
    weight.write_bytes(b"fixture-onxx")
    manifest = tmp_path / "models.json"
    manifest.write_text(json.dumps({"models": [{
        "id": "pothole-special", "path": "special.onnx",
        "sha256": digest or hashlib.sha256(weight.read_bytes()).hexdigest(),
        "source": "fixture", "license": "MIT", "classes": names or ["pothole"],
        "class_map": {"pothole": mapped}, "input_size": 640,
        "conf_threshold": 0.3, "enabled": True,
    }]}), encoding="utf-8")
    return manifest


def test_external_onnx_loads_with_verified_digest_and_real_class_order(monkeypatch, tmp_path):
    import onnxruntime as ort
    monkeypatch.setattr(ort, "InferenceSession", FakeSession)
    models, errors = load_optional_models(_manifest(tmp_path))
    assert errors == {}
    assert [model.id for model in models] == ["pothole-special"]
    assert [row["cls"] for row in models[0].detect_frames([np.zeros((64, 64, 3), dtype=np.uint8)])[0]] == ["pothole"]
    row = models[0].detect_frames([np.zeros((64, 64, 3), dtype=np.uint8)])[0][0]
    assert row["model_id"] == "pothole-special"
    assert row["model_sha256"] == hashlib.sha256(b"fixture-onxx").hexdigest()


def test_primary_session_loads_the_bytes_that_were_hashed(monkeypatch, tmp_path):
    import onnxruntime as ort
    weight = tmp_path / "primary.onnx"
    weight.write_bytes(b"primary-a")
    loaded = []

    def open_model(model, **kwargs):
        weight.write_bytes(b"primary-b")
        loaded.append(model if isinstance(model, bytes) else Path(model).read_bytes())
        return PrimarySession()

    monkeypatch.setattr(service, "MODEL_PATH", str(weight))
    monkeypatch.setenv("AI_DEVICE", "cpu")
    monkeypatch.setenv("CLASSES_JSON", json.dumps(service.ROAD_CLASSES))
    monkeypatch.setattr(ort, "InferenceSession", open_model)
    for name in ("_session", "_model_info", "_load_error", "INPUT_SIZE", "CLASSES",
                 "CONF_THRESHOLD", "CLASS_THRESHOLDS"):
        monkeypatch.setattr(service, name, getattr(service, name))
    monkeypatch.setattr(PrimarySession, "get_modelmeta", lambda self: type("Meta", (), {
        "custom_metadata_map": {},
    })())

    service.load_model()
    assert service.health()["model"]["sha256"] == hashlib.sha256(b"primary-a").hexdigest()
    assert loaded == [b"primary-a"]


def test_optional_session_loads_the_bytes_that_were_hashed(monkeypatch, tmp_path):
    import onnxruntime as ort
    manifest = _manifest(tmp_path)
    loaded = []

    def open_model(model, **kwargs):
        (tmp_path / "special.onnx").write_bytes(b"replacement")
        loaded.append(model if isinstance(model, bytes) else Path(model).read_bytes())
        return FakeSession()

    monkeypatch.setattr(ort, "InferenceSession", open_model)
    models, errors = load_optional_models(manifest)
    assert not errors
    assert models[0].sha256 == hashlib.sha256(b"fixture-onxx").hexdigest()
    assert loaded == [b"fixture-onxx"]


def test_external_onnx_rejects_wrong_digest_or_ambiguous_class_map(monkeypatch, tmp_path):
    import onnxruntime as ort
    monkeypatch.setattr(ort, "InferenceSession", FakeSession)
    models, errors = load_optional_models(_manifest(tmp_path, digest="0" * 64))
    assert models == [] and "pothole-special" in errors
    models, errors = load_optional_models(_manifest(tmp_path, mapped="vehicle"))
    assert models == [] and "pothole-special" in errors
    models, errors = load_optional_models(_manifest(tmp_path, names=["crack"]))
    assert models == [] and "pothole-special" in errors
    monkeypatch.setattr(ort, "InferenceSession", WrongOutputSession)
    models, errors = load_optional_models(_manifest(tmp_path))
    assert models == [] and "pothole-special" in errors


def test_dynamic_external_model_processes_two_frames_in_one_run(monkeypatch, tmp_path):
    import onnxruntime as ort
    monkeypatch.setattr(ort, "InferenceSession", DynamicSession)
    models, errors = load_optional_models(_manifest(tmp_path))
    assert errors == {}
    session = models[0].session
    assert len(models[0].detect_frames([np.zeros((64, 64, 3), dtype=np.uint8)] * 2)) == 2
    assert session.calls == 2  # one startup probe and one two-frame batch


def test_health_reports_failed_optional_model(monkeypatch):
    monkeypatch.setattr(service, "_session", object())
    monkeypatch.setattr(service, "_extra_models", [])
    monkeypatch.setattr(service, "_extra_errors", {"candidate": "sha mismatch"})
    health = service.health()
    assert health["model_loaded"] is True
    assert health["model_status"] == "degraded"
    assert health["extra_model_errors"] == {"candidate": "sha mismatch"}


def test_cross_model_merge_keeps_highest_confidence_for_same_box():
    base = {"cls": "pothole", "category": "B", "conf": 0.8,
            "bbox": [0.2, 0.2, 0.3, 0.3], "area": 0.09}
    extra = {**base, "conf": 0.7, "bbox": [0.21, 0.21, 0.3, 0.3]}
    other = {**base, "cls": "water", "conf": 0.9}
    assert merge_detections([base, extra, other], 0.45) == [other, base]


def test_image_and_video_api_merge_optional_model_results(monkeypatch):
    class OptionalModel:
        id = "optional"
        classes = ["rock"]

        def to_dict(self):
            return {"id": self.id, "classes": self.classes}

        def detect_frames(self, frames, conf=None, iou=0.45):
            return [[{"cls": "rock", "category": "A", "conf": 0.8,
                      "bbox": [0.1, 0.1, 0.2, 0.2], "area": 0.04,
                      "model_id": self.id, "model_sha256": "b" * 64}]
                    for _ in frames]

    monkeypatch.setattr(service, "_extra_models", [OptionalModel()])
    monkeypatch.setattr(service, "_extra_errors", {})
    monkeypatch.setattr(service, "INPUT_SIZE", 640)
    monkeypatch.setattr(service, "CLASSES", service.ROAD_CLASSES)
    monkeypatch.setattr(service, "_session", PrimarySession())
    monkeypatch.setattr(service, "_model_info", {"input": "images", "input_shape": [1, 3, 640, 640],
                                                  "source": "fixture", "license": "MIT", "sha256": "a" * 64})
    data = cv2.imencode(".jpg", np.zeros((64, 64, 3), dtype=np.uint8))[1].tobytes()
    client = TestClient(service.app)
    single = client.post("/detect", files={"file": ("a.jpg", io.BytesIO(data), "image/jpeg")})
    assert single.status_code == 200
    assert {row["cls"]: row["model_sha256"] for row in single.json()["detections"]} == {
        "pothole": "a" * 64, "rock": "b" * 64,
    }
    batch = client.post("/detect-batch", files=[
        ("files", ("a.jpg", io.BytesIO(data), "image/jpeg")),
        ("files", ("b.jpg", io.BytesIO(data), "image/jpeg")),
    ])
    assert batch.status_code == 200
    assert [[row["cls"] for row in rows] for rows in batch.json()["results"]] == [
        ["pothole", "rock"], ["pothole", "rock"]]
    assert [[row["model_sha256"] for row in rows] for rows in batch.json()["results"]] == [
        ["a" * 64, "b" * 64], ["a" * 64, "b" * 64]]
    assert "rock" in service.health()["classes"]
