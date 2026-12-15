"""抽帧选择器与难例池单元测试。"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services.screening_sample import select_candidates, ScreenCandidate
from app.services.hard_example import collect, CollectResult


def test_select_candidates_interval_below_2_raises():
    db = SimpleNamespace(query=MagicMock())
    with pytest.raises(ValueError, match="2 秒"):
        select_candidates(1, 1.5, 60, db)


def test_select_candidates_max_60_hard_cap():
    frames = [SimpleNamespace(image_id=i, frame_index=i, timestamp_ms=i * 3000)
              for i in range(100)]
    db = SimpleNamespace()
    mock_query = MagicMock()
    mock_query.filter.return_value.order_by.return_value.all.return_value = frames
    mock_query.filter.return_value.order_by.return_value.all.return_value = frames
    db.query = MagicMock(return_value=mock_query)

    result = select_candidates(1, 2.0, 100, db)
    assert len(result) <= 60


def test_select_candidates_empty_returns_empty():
    db = SimpleNamespace()
    mock_query = MagicMock()
    mock_query.filter.return_value.order_by.return_value.all.return_value = []
    db.query = MagicMock(return_value=mock_query)
    result = select_candidates(1, 2.0, 60, db)
    assert result == []


def test_hard_example_no_vlm_judgement_returns_none():
    db = SimpleNamespace()
    mock_query = MagicMock()
    mock_query.filter.return_value.filter.return_value.order_by.return_value.first.return_value = None
    db.query = MagicMock(return_value=mock_query)
    result = collect(1, "A01", 3, 1, db)
    assert result is None


def test_hard_example_class_diff_collected():
    from app.models import AiJudgement
    judgement = SimpleNamespace(
        id=1, cls="A01", severity_hint="严重", is_decidable=True, status="judged",
    )
    db = SimpleNamespace()
    mock_q = MagicMock()
    mock_q.filter.return_value.filter.return_value.order_by.return_value.first.return_value = judgement
    count_q = MagicMock()
    count_q.filter.return_value.filter.return_value.count.return_value = 0
    db.query = MagicMock(side_effect=[mock_q, count_q])
    db.add = MagicMock()
    db.flush = MagicMock()

    result = collect(1, "B01", 3, 1, db)
    assert result is not None
    assert result.collected is True
    assert result.diff_type == "class_diff"


def test_hard_example_no_diff_not_collected():
    judgement = SimpleNamespace(
        id=1, cls="A01", severity_hint="严重", is_decidable=True, status="judged",
    )
    db = SimpleNamespace()
    mock_q = MagicMock()
    mock_q.filter.return_value.filter.return_value.order_by.return_value.first.return_value = judgement
    db.query = MagicMock(return_value=mock_q)

    result = collect(1, "A01", 3, 1, db)
    assert result is not None
    assert result.collected is False