from datetime import date

from app.api.dashboard import build_daily_series


def test_daily_series_fills_missing_days_without_inventing_counts():
    series = build_daily_series(
        [(date(2026, 11, 1), 3), (date(2026, 10, 30), 1)],
        end=date(2026, 11, 1),
        days=4,
    )

    assert series == {
        "key": "inspection_tasks",
        "name": "巡检任务趋势",
        "labels": ["10-29", "10-30", "10-31", "11-01"],
        "values": [0, 1, 0, 3],
        "unit": "项",
    }
