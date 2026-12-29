from scripts.reset_demo import BUSINESS_TABLES


def test_demo_reset_clears_video_tables_before_tasks_and_images():
    assert "video_job_frames" in BUSINESS_TABLES
    assert "video_inspection_jobs" in BUSINESS_TABLES
    assert BUSINESS_TABLES.index("video_job_frames") < BUSINESS_TABLES.index("images")
    assert BUSINESS_TABLES.index("video_inspection_jobs") < BUSINESS_TABLES.index("tasks")


def test_reset_orders_before_referenced_records():
    assert BUSINESS_TABLES.index("maintenance_manuals") < BUSINESS_TABLES.index("work_orders")
    assert BUSINESS_TABLES.index("review_submissions") < BUSINESS_TABLES.index("detections")
