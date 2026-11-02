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
