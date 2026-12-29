from datetime import date

from app.api.dashboard import build_daily_series, build_workload_series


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


def test_workload_series_reports_daily_counts_without_estimates():
    rows = build_workload_series(
        completed_rows=[(date(2026, 11, 1), 2)],
        image_rows=[(date(2026, 10, 31), 5), (date(2026, 11, 1), 3)],
        detection_rows=[],
        order_rows=[("2026-10-30", 1)],
        end=date(2026, 11, 1),
        days=3,
    )

    assert rows == [
        {"date": "2026-10-30", "label": "10-30", "completed_tasks": 0, "images": 0,
         "detections": 0, "orders": 1, "total": 1},
        {"date": "2026-10-31", "label": "10-31", "completed_tasks": 0, "images": 5,
         "detections": 0, "orders": 0, "total": 5},
        {"date": "2026-11-01", "label": "11-01", "completed_tasks": 2, "images": 3,
         "detections": 0, "orders": 0, "total": 5},
    ]
