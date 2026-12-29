import hashlib
from io import BytesIO

import pytest

import download_model as module


def test_verified_download_is_atomic_and_idempotent(tmp_path, monkeypatch):
    content = b"valid model fixture"
    monkeypatch.setattr(module, "SIZE", len(content))
    monkeypatch.setattr(module, "SHA256", hashlib.sha256(content).hexdigest())
    calls = []

    def opener(url):
        calls.append(url)
        return BytesIO(content)

    target = tmp_path / "model.onnx"
    assert module.download_model(target, opener) == target
    assert module.download_model(target, opener) == target
    assert target.read_bytes() == content
    assert len(calls) == 1


def test_bad_download_preserves_existing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "SIZE", 4)
    monkeypatch.setattr(module, "SHA256", hashlib.sha256(b"good").hexdigest())
    target = tmp_path / "model.onnx"
    target.write_bytes(b"old")
    with pytest.raises(ValueError):
        module.download_model(target, lambda _: BytesIO(b"bad!"))
    assert target.read_bytes() == b"old"
    assert not (tmp_path / "model.onnx.part").exists()
