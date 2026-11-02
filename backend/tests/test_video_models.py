from datetime import datetime

from app.models.video_inspection import VideoInspectionJob, VideoJobFrame


def test_video_models_expose_persistent_job_and_frame_association():
    assert VideoInspectionJob.__tablename__ == "video_inspection_jobs"
    assert VideoJobFrame.__tablename__ == "video_job_frames"
    assert {"job_id", "image_id", "frame_index", "timestamp_ms"}.issubset(
        VideoJobFrame.__table__.columns.keys()
    )


def test_video_job_serializes_processing_state_without_leaking_absolute_path():
    job = VideoInspectionJob(
        id=7, task_id=3, uploader_id=9, filename="flight.mp4",
        storage_path="TASK-1/abc.mp4", size_bytes=1024, checksum="sha",
        status="processing", progress_percent=35, sample_interval_seconds=2.0,
        total_frames=300, sampled_frames=12, positive_frames=2, detection_count=4,
        result_image_ids="[11, 12]", started_at=datetime(2026, 11, 2, 8, 0, 0),
    )

    payload = job.to_dict()

    assert payload["id"] == 7
    assert payload["status"] == "processing"
    assert payload["result_image_ids"] == [11, 12]
    assert payload["sample_interval_seconds"] == 2.0
    assert "private_uploads" not in str(payload)
