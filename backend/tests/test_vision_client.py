from app.services import ai_client


class FakeResponse:
    def raise_for_status(self): pass
    def json(self): return {"model_loaded": False}


class FakeClient:
    def __init__(self, captured, **kwargs):
        captured.update(kwargs)
    def __enter__(self): return self
    def __exit__(self, *_args): pass
    def get(self, _url): return FakeResponse()


def test_local_vision_service_bypasses_machine_proxy(monkeypatch):
    captured = {}
    monkeypatch.setattr(ai_client.httpx, "Client", lambda **kwargs: FakeClient(captured, **kwargs))

    ai_client.health()

    assert captured["trust_env"] is False


def test_video_frames_are_sent_in_one_ordered_batch(monkeypatch):
    captured = {}

    class BatchResponse:
        status_code = 200
        def json(self): return {"results": [[{"cls": "pothole"}], []]}

    class BatchClient(FakeClient):
        def post(self, url, files, data):
            captured.update(url=url, files=files, data=data)
            return BatchResponse()

    monkeypatch.setattr(ai_client.httpx, "Client", lambda **kwargs: BatchClient(captured, **kwargs))
    result = ai_client.detect_jpegs([b"first", b"second"])

    assert result == [[{"cls": "pothole"}], []]
    assert captured["url"].endswith("/detect-batch")
    assert [entry[1][1] for entry in captured["files"]] == [b"first", b"second"]
    assert captured["data"] == {"iou": 0.45}
    assert captured["trust_env"] is False
