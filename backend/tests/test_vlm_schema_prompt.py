"""JSON schema 校验与 prompt 加载单元测试。"""
import pytest

from app.services.prompt_loader import load, render, PromptLoadError
from app.services.vlm_judge import validate_judgement


def test_load_existing_template():
    text, version = load("screen", "v1.0.0")
    assert text.strip()
    assert version == "v1.0.0"


def test_load_missing_template_raises():
    with pytest.raises(PromptLoadError):
        load("nonexistent", "v9.9.9")


def test_render_injects_candidates_and_context():
    rendered = render("screen", "v1.0.0", ["A01", "B01"], {"road": "G42"})
    assert "A01" in rendered
    assert "B01" in rendered
    assert "G42" in rendered


def test_render_empty_context():
    rendered = render("screen", "v1.0.0", ["A01"], None)
    assert "A01" in rendered


def test_validate_judgement_full_compliant():
    assert validate_judgement({
        "is_decidable": True, "is_disease": True,
        "cls": "A01", "severity_hint": "严重",
        "evidence": "裂缝可见", "confidence": 0.85,
    }) is True


def test_validate_judgement_undecidable_minimal():
    assert validate_judgement({"is_decidable": False}) is True


def test_validate_judgement_undecidable_with_nulls():
    assert validate_judgement({
        "is_decidable": False, "is_disease": None,
        "cls": None, "confidence": None,
    }) is True


def test_validate_judgement_decidable_requires_all_fields():
    assert validate_judgement({
        "is_decidable": True, "is_disease": True, "cls": "A01",
    }) is False


def test_validate_judgement_cls_too_long():
    assert validate_judgement({
        "is_decidable": True, "is_disease": True,
        "cls": "X" * 31, "confidence": 0.5,
    }) is False


def test_validate_judgement_not_object():
    assert validate_judgement("not a dict") is False