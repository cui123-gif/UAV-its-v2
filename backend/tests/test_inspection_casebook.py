"""Executable cases WB-01 through WB-09 in docs/测试用例."""
from types import SimpleNamespace

import pytest

from app.services import assessment
from app.services.state_machine import IllegalTransition, assert_transition


@pytest.mark.parametrize("state,action,target", [
    ("pending", "start", "running"),
    ("running", "pause", "paused"),
    ("paused", "resume", "running"),
    ("running", "complete", "completed"),
    ("running", "abort", "aborted"),
    ("pending", "cancel", "cancelled"),
    ("paused", "cancel", "cancelled"),
])
def test_valid_edges(state, action, target):
    assert assert_transition(state, action) == target


@pytest.mark.parametrize("state,action,allowed", [
    ("running", "start", ["abort", "complete", "pause"]),
    ("paused", "complete", ["cancel", "resume"]),
    ("completed", "start", []),
    ("cancelled", "resume", []),
    ("aborted", "resume", []),
])
def test_invalid_edges(state, action, allowed):
    with pytest.raises(IllegalTransition) as error:
        assert_transition(state, action)
    assert (error.value.status, error.value.action) == (state, action)
    assert error.value.allowed_actions == allowed


@pytest.mark.parametrize("cls,level,conf,expected,dims,risk", [
    ("rock", 3, 0.8499, 3, (4, 3, 3, 4), 7.2),
    ("rock", 3, 0.85, 3, (5, 3, 3, 4), 7.9),
    ("rock", 4, 0.99, 4, (5, 4, 4, 5), 9.2),
    ("rock", 1, 0.0, 1, (1, 1, 1, 1), 2.0),
    ("pothole", None, None, 3, (4, 3, 3, 4), 7.2),
    ("unknown", None, None, 2, (2, 1, 1, 2), 3.2),
], ids=["WB-04", "WB-05", "WB-06", "WB-07", "WB-08", "WB-09"])
def test_risk(monkeypatch, cls, level, conf, expected, dims, risk):
    advice = (None, None, None) if cls == "unknown" else ("成因", "处置", 100)
    monkeypatch.setattr(assessment.rag, "build_advice", lambda _: advice)
    result = assessment.evaluate(SimpleNamespace(cls=cls, level=level, conf=conf))
    assert result["level"] == expected
    assert result["dimensions"] == dict(zip(
        ("severity", "extent", "development", "urgency"), dims
    ))
    assert result["risk_index"] == risk
    if cls == "unknown":
        assert "暂无知识库条目" in result["cause_analysis"]
        assert "现场核查" in result["suggestion"]
    else:
        assert (result["cause_analysis"], result["suggestion"], result["est_cost"]) == advice
