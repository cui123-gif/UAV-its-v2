"""VLM 客户端与判定编排单元测试。"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services.llm_client import LLMServiceError
from app.services.vlm_client import VLMClient
from app.services.vlm_judge import (
    JudgementResult, judge, validate_judgement, JUDGEMENT_SCHEMA,
)


def test_vlm_client_unconfigured_raises_503(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_vision_enabled", False)
    monkeypatch.setattr(settings, "llm_vision_api_key", "")
    monkeypatch.setattr(settings, "llm_vision_base_url", "")
    client = VLMClient()
    with pytest.raises(LLMServiceError) as exc_info:
        client.judge("base64data", "prompt")
    assert exc_info.value.status_code == 503


def test_vlm_client_temperature_always_zero(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_vision_enabled", True)
    monkeypatch.setattr(settings, "llm_vision_api_key", "a" * 32)
    monkeypatch.setattr(settings, "llm_vision_base_url", "http://vlm.local/v1")
    monkeypatch.setattr(settings, "llm_vision_model", "glm-4v")

    captured = {}

    class FakeResponse:
        status_code = 200
        def json(self):
            return {"choices": [{"message": {"content": '{"is_decidable": true}'}}]}

    def fake_post(endpoint, json=None, headers=None):
        captured["payload"] = json
        return FakeResponse()

    with patch("httpx.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.__enter__ = lambda self: mock_client
        mock_client.__exit__ = lambda self, *a: None
        mock_client.post = fake_post
        mock_client_cls.return_value = mock_client
        client = VLMClient()
        client.judge("base64data", "prompt")

    assert captured["payload"]["temperature"] == 0


def test_validate_judgement_compliant():
    assert validate_judgement({
        "is_decidable": True, "is_disease": True,
        "cls": "A01", "confidence": 0.8,
    }) is True


def test_validate_judgement_missing_is_decidable():
    assert validate_judgement({"is_disease": True}) is False


def test_validate_judgement_decidable_missing_cls():
    assert validate_judgement({
        "is_decidable": True, "is_disease": True, "confidence": 0.5,
    }) is False


def test_validate_judgement_undecidable_passes():
    assert validate_judgement({"is_decidable": False}) is True


def test_validate_judgement_confidence_out_of_range():
    assert validate_judgement({
        "is_decidable": True, "is_disease": False,
        "cls": None, "confidence": 1.5,
    }) is False


def test_judge_vlm_unconfigured_degrades(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_vision_enabled", False)
    monkeypatch.setattr(settings, "llm_vision_api_key", "")
    monkeypatch.setattr(settings, "llm_vision_base_url", "")
    monkeypatch.setattr(settings, "llm_vision_model", "glm-4v")

    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None

    result = judge("b64", "checksum", "screen", "v1.0.0", {}, db, image_id=1)
    assert result.status == "degraded"
    assert result.is_disease is None