from types import SimpleNamespace

from app.services import detect_pipeline


class FakeQuery:
    def __init__(self, images): self.images = images
    def filter(self, *_args): return self
    def all(self): return self.images


class FakeDb:
    def __init__(self, images): self.images = images
    def query(self, _model): return FakeQuery(self.images)
    def commit(self): pass


def test_batch_total_counts_eligible_images(monkeypatch):
    images = [SimpleNamespace(id=1, format="JPEG", storage_path="a.jpg", detect_status="undetected"),
              SimpleNamespace(id=2, format="TIFF", storage_path="b.tif", detect_status="undetected")]
    monkeypatch.setattr(detect_pipeline.ai_client, "detect_image", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(detect_pipeline, "save_detections", lambda _db, image, _raw: setattr(image, "detect_status", "detected") or [])
    task = SimpleNamespace(id=9, progress_percent=0)

    result = detect_pipeline.detect_batch(FakeDb(images), task)

    assert result["total"] == 2
    assert result["success"] == 2
    assert result["failed"] == 0
