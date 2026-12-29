import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.db import Base
from app.models import Detection, Image, Review, Task, VideoInspectionJob, VideoJobFrame
from app.services import storage, video_inspection


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 100}

    @event.listens_for(Session, "before_flush")
    def assign_sqlite_bigint_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                sequence["value"] += 1
                obj.id = sequence["value"]

    return Session


def make_video(path: Path, frames=6, fps=2.0):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (48, 32))
    assert writer.isOpened()
    for i in range(frames):
        writer.write(np.full((32, 48, 3), 20 + i * 20, dtype=np.uint8))
    writer.release()


def seed_job(Session, private_root: Path, filename="flight.avi"):
    make_video(private_root / filename)
    with Session() as db:
        task = Task(id=1, code="TASK-001", name="真实飞行测试", status="running", image_count=0)
        job = VideoInspectionJob(
            id=2, task_id=1, uploader_id=None, filename=filename, storage_path=filename,
            video_format="AVI", size_bytes=(private_root / filename).stat().st_size,
            checksum="video-sha", status="queued", progress_percent=0,
            sample_interval_seconds=1.0,
        )
        db.add_all([task, job]); db.commit()
    return job.id


def configure(monkeypatch, tmp_path):
    private = tmp_path / "private"; public = tmp_path / "public"
    private.mkdir(); public.mkdir()
    test_settings = SimpleNamespace(
        video_private_path=private, upload_path=public, video_max_sampled_frames=10,
        ai_conf_threshold=0.30, ai_iou_threshold=0.45,
        video_dedup_iou=0.50, video_dedup_ratio=0.70,
    )
    monkeypatch.setattr(video_inspection, "settings", test_settings)
    monkeypatch.setattr(storage, "settings", test_settings)
    return private, public


def raw_detection():
    return [{"cls": "surface_damage", "conf": 0.91, "bbox": [0.1, 0.2, 0.3, 0.2]}]


def test_process_video_persists_only_positive_sampled_frames(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    calls = {"count": 0}

    def detector(_path, **_kwargs):
        calls["count"] += 1
        if calls["count"] not in {1, 3}:
            return []
        # 两帧病害位置不同，避免被帧间去重判定为同一画面
        x = 0.1 if calls["count"] == 1 else 0.6
        return [{"cls": "surface_damage", "conf": 0.91, "bbox": [x, 0.2, 0.3, 0.2]}]

    video_inspection.process_video_job(job_id, session_factory=Session, detector=detector)

    with Session() as db:
        job = db.get(VideoInspectionJob, job_id); task = db.get(Task, 1)
        assert (job.status, job.progress_percent, job.sampled_frames) == ("completed", 100, 3)
        assert (job.positive_frames, job.detection_count) == (2, 2)
        assert len(json.loads(job.result_image_ids)) == 2
        assert db.query(Image).count() == 2
        assert db.query(Detection).count() == 2
        assert db.query(VideoJobFrame).count() == 2
        ordered = db.query(Detection).order_by(Detection.id).all()
        assert len(ordered) == 2
        for detection, expected_track in zip(ordered, (1, 2)):
            image = db.get(Image, detection.image_id)
            assert json.loads(image.meta_raw)["track_ids"] == {str(detection.id): expected_track}
        assert task.image_count == 2
        output = video_inspection.annotated_video_path(job)
        assert output.is_file()
        rendered = cv2.VideoCapture(str(output))
        assert rendered.isOpened()
        assert int(rendered.get(cv2.CAP_PROP_FRAME_COUNT)) == 6
        ok, first_frame = rendered.read()
        rendered.release()
        assert ok
        assert first_frame[:, :, 1].max() > 100  # yellow detection outline


def test_process_image_persists_positive_result_without_creating_video(tmp_path, monkeypatch):
    private, public = configure(monkeypatch, tmp_path)
    source = private / "road.png"
    assert cv2.imwrite(str(source), np.full((32, 48, 3), 80, dtype=np.uint8))
    Session = make_session()
    with Session() as db:
        db.add(Task(id=1, code="TASK-001", name="图片检测", status="running", image_count=0))
        db.add(VideoInspectionJob(
            id=2, task_id=1, filename="road.png", storage_path="road.png",
            video_format="PNG", size_bytes=source.stat().st_size, checksum="image-sha",
            status="queued", progress_percent=0, sample_interval_seconds=2.0,
        ))
        db.commit()

    video_inspection.process_video_job(2, session_factory=Session, detector=lambda *_a, **_k: raw_detection())

    with Session() as db:
        job = db.get(VideoInspectionJob, 2)
        image = db.query(Image).one()
        detection = db.query(Detection).one()
        frame = db.query(VideoJobFrame).one()
        assert (job.status, job.progress_percent, job.total_frames, job.sampled_frames) == (
            "completed", 100, 1, 1,
        )
        assert (job.positive_frames, job.detection_count) == (1, 1)
        assert json.loads(job.result_image_ids) == [image.id]
        assert (image.format, image.width, image.height, image.detect_status) == (
            "JPEG", 48, 32, "detected",
        )
        assert json.loads(image.meta_raw)["media_type"] == "image"
        assert (public / image.storage_path).is_file()
        assert detection.review_status == "pending"
        assert (frame.frame_index, frame.timestamp_ms) == (0, 0)
        assert db.get(Task, 1).image_count == 1
        assert not video_inspection.annotated_video_path(job).exists()


def test_same_video_processing_publishes_independent_results_to_shared_modules(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); first_id = seed_job(Session, private)
    (private / "repeat.avi").write_bytes((private / "flight.avi").read_bytes())
    with Session() as db:
        first = db.get(VideoInspectionJob, first_id)
        db.add(VideoInspectionJob(
            id=3, task_id=first.task_id, uploader_id=first.uploader_id,
            filename="repeat.avi", storage_path="repeat.avi", video_format="AVI",
            size_bytes=first.size_bytes, checksum=first.checksum, status="queued",
            progress_percent=0, sample_interval_seconds=1.0,
        ))
        db.commit()

    calls = {"count": 0}

    def varying_detection(_path, **_kwargs):
        # 各帧病害位置错开，避免被帧间去重判定为同一画面
        calls["count"] += 1
        x = 0.05 + (calls["count"] % 3) * 0.2
        return [{"cls": "surface_damage", "conf": 0.91, "bbox": [x, 0.2, 0.3, 0.2]}]

    for job_id in (first_id, 3):
        video_inspection.process_video_job(
            job_id, session_factory=Session, detector=varying_detection,
        )

    with Session() as db:
        first = db.get(VideoInspectionJob, first_id)
        second = db.get(VideoInspectionJob, 3)
        images = db.query(Image).order_by(Image.id).all()
        detections = db.query(Detection).order_by(Detection.id).all()
        frames = db.query(VideoJobFrame).order_by(VideoJobFrame.id).all()
        assert (first.status, second.status) == ("completed", "completed")
        assert first.checksum == second.checksum
        assert len(images) == len(detections) == 6
        assert {image.task_id for image in images} == {1}
        assert all(image.detect_status == "detected" for image in images)
        assert all(detection.task_id == 1 and detection.review_status == "pending"
                   for detection in detections)
        assert {row.job_id for row in frames} == {first_id, 3}
        first_ids = set(json.loads(first.result_image_ids))
        second_ids = set(json.loads(second.result_image_ids))
        assert first_ids.isdisjoint(second_ids)
        assert first_ids | second_ids == {image.id for image in images}
        assert db.get(Task, 1).image_count == 6


def test_process_video_completes_truthfully_when_no_disease_is_detected(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)

    video_inspection.process_video_job(job_id, session_factory=Session, detector=lambda *_a, **_k: [])

    with Session() as db:
        job = db.get(VideoInspectionJob, job_id)
        assert job.status == "completed"
        assert job.positive_frames == 0
        assert job.detection_count == 0
        assert db.query(Image).count() == 0


def test_default_video_detector_sends_ordered_batches_without_temporary_files(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    received = []
    clients = []
    lifecycle = []
    class FakeConnection:
        def __enter__(self):
            lifecycle.append("opened")
            return self
        def __exit__(self, *_args):
            lifecycle.append("closed")
    connection = FakeConnection()
    monkeypatch.setattr(video_inspection.ai_client, "video_client", lambda: connection)

    def detect_batch(frames, **kwargs):
        received.append(frames)
        clients.append(kwargs["client"])
        return [[] for _ in frames]
    monkeypatch.setattr(video_inspection.ai_client, "detect_jpegs", detect_batch)
    monkeypatch.setattr(video_inspection.tempfile, "NamedTemporaryFile",
                        lambda **_k: (_ for _ in ()).throw(AssertionError("temporary JPEG created")))

    video_inspection.process_video_job(job_id, session_factory=Session)

    assert [len(batch) for batch in received] == [4, 2]
    assert clients == [connection, connection]
    assert lifecycle == ["opened", "closed"]
    assert all(item.startswith(b"\xff\xd8") for batch in received for item in batch)
    with Session() as db:
        assert db.get(VideoInspectionJob, job_id).status == "completed"


def test_batched_detections_keep_original_frame_order_for_keyframes(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    calls = 0
    def detect_batch(frames, **_kwargs):
        nonlocal calls
        start = calls
        calls += len(frames)
        results = []
        for index in range(len(frames)):
            global_index = start + index
            if global_index in {0, 4}:
                # 两帧阳性病害位置不同，避免被帧间去重判定为同一画面
                x = 0.1 if global_index == 0 else 0.6
                results.append([{"cls": "surface_damage", "conf": 0.91, "bbox": [x, 0.2, 0.3, 0.2]}])
            else:
                results.append([])
        return results
    monkeypatch.setattr(video_inspection.ai_client, "detect_jpegs", detect_batch)

    video_inspection.process_video_job(job_id, session_factory=Session)

    with Session() as db:
        job = db.get(VideoInspectionJob, job_id)
        assert job.status == "completed"
        assert (job.sampled_frames, job.positive_frames, job.detection_count) == (3, 2, 2)
        assert [row.frame_index for row in db.query(VideoJobFrame).order_by(VideoJobFrame.frame_index)] == [0, 4]


def test_model_failure_marks_job_failed_but_keeps_prior_positive_frame(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    calls = {"count": 0}

    def detector(_path, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("model offline")
        return raw_detection()

    video_inspection.process_video_job(job_id, session_factory=Session, detector=detector)

    with Session() as db:
        job = db.get(VideoInspectionJob, job_id)
        assert job.status == "failed"
        assert "model offline" in job.error_message
        assert db.query(Image).count() == 1
        assert db.query(VideoJobFrame).count() == 1
        assert not video_inspection.annotated_video_path(job).exists()


def test_corrupt_video_fails_without_creating_images(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session()
    (private / "broken.mp4").write_bytes(b"not a video")
    with Session() as db:
        db.add(Task(id=1, code="TASK-001", name="损坏视频", status="running", image_count=0))
        db.add(VideoInspectionJob(id=2, task_id=1, filename="broken.mp4", storage_path="broken.mp4",
            video_format="MP4", size_bytes=11, checksum="broken", status="queued",
            progress_percent=0, sample_interval_seconds=2.0)); db.commit()

    video_inspection.process_video_job(2, session_factory=Session, detector=lambda *_a, **_k: raw_detection())

    with Session() as db:
        assert db.get(VideoInspectionJob, 2).status == "failed"
        assert db.query(Image).count() == 0


def test_cleanup_is_idempotent_and_recover_marks_interrupted_jobs(tmp_path, monkeypatch):
    private, public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    video_inspection.process_video_job(job_id, session_factory=Session, detector=lambda *_a, **_k: raw_detection())

    with Session() as db:
        job = db.get(VideoInspectionJob, job_id)
        image_paths = [public / image.storage_path for image in db.query(Image).all()]
        video_inspection.cleanup_job_results(db, job)
        video_inspection.cleanup_job_results(db, job)
        job.status = "processing"; db.commit()
        assert video_inspection.recover_interrupted_jobs(db) == 1
        assert job.status == "failed"
        assert job.positive_frames == 0
        assert db.get(Task, 1).image_count == 0
        assert db.query(Image).count() == 0
        assert db.query(Detection).count() == 0
        assert all(not path.exists() for path in image_paths)


def test_video_executor_is_single_worker_to_protect_model_service():
    assert video_inspection.VIDEO_EXECUTOR._max_workers == 1


def test_completed_job_cannot_be_processed_twice(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    video_inspection.process_video_job(job_id, session_factory=Session, detector=lambda *_a, **_k: raw_detection())

    video_inspection.process_video_job(job_id, session_factory=Session, detector=lambda *_a, **_k: raw_detection())

    with Session() as db:
        assert db.get(VideoInspectionJob, job_id).status == "completed"
        # 3 帧病害位置完全一致，帧间去重后仅保留 1 张
        assert db.query(Image).count() == 1
        assert db.query(Detection).count() == 1
        assert db.query(VideoJobFrame).count() == 1


def test_expired_worker_cannot_publish_its_late_inference_result(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session()
    job_id = seed_job(Session, private)

    def delayed_detector(_path, **_kwargs):
        with Session() as db:
            # A current attempt must survive the recovery sweep.
            assert video_inspection.expire_stalled_video_jobs(db, 300) == 0
            job = db.get(VideoInspectionJob, job_id)
            job.updated_at = db.query(func.now()).scalar() - timedelta(minutes=6)
            db.commit()
            assert video_inspection.expire_stalled_video_jobs(db, 300) == 1
        return raw_detection()

    video_inspection.process_video_job(job_id, session_factory=Session, detector=delayed_detector)

    with Session() as db:
        job = db.get(VideoInspectionJob, job_id)
        assert job.status == "failed"
        assert db.query(VideoJobFrame).count() == 0
        assert not video_inspection.annotated_video_path(job).exists()
        assert list(private.glob("*.partial.mp4")) == []


def test_api_restart_leaves_external_worker_attempt_active(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session()
    job_id = seed_job(Session, private)
    monkeypatch.setattr(main, "SessionLocal", Session)
    monkeypatch.setattr(main, "settings", SimpleNamespace(app_env="prod", video_worker_external=True))
    monkeypatch.setattr(main, "seed", lambda db: None)
    monkeypatch.setattr(main, "purge_expired", lambda db: None)

    def detector(_path, **_kwargs):
        with TestClient(main.app) as client:
            assert client.get("/api/health/live").status_code == 200
        with Session() as db:
            assert db.get(VideoInspectionJob, job_id).status == "processing"
        return raw_detection()

    video_inspection.process_video_job(job_id, session_factory=Session, detector=detector)

    with Session() as db:
        job = db.get(VideoInspectionJob, job_id)
        assert job.status == "completed"
        assert video_inspection.annotated_video_path(job).is_file()


def test_recovery_resubmits_queued_jobs_and_fails_interrupted_jobs(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); queued_id = seed_job(Session, private)
    with Session() as db:
        second = VideoInspectionJob(id=3, task_id=1, filename="running.avi", storage_path="flight.avi",
            video_format="AVI", size_bytes=10, checksum="running", status="processing",
            progress_percent=20, sample_interval_seconds=1)
        db.add(second); db.commit()
        submitted = []
        monkeypatch.setattr(video_inspection, "submit_video_job", lambda job_id: submitted.append(job_id))

        assert video_inspection.recover_interrupted_jobs(db) == 2
        assert submitted == [queued_id]
        assert db.get(VideoInspectionJob, queued_id).status == "queued"
        assert db.get(VideoInspectionJob, 3).status == "failed"


def test_cleanup_refuses_results_that_entered_manual_review(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    video_inspection.process_video_job(job_id, session_factory=Session, detector=lambda *_a, **_k: raw_detection())
    with Session() as db:
        detection = db.query(Detection).first()
        db.add(Review(detection_id=detection.id, action="confirm", comment="已人工确认")); db.commit()
        job = db.get(VideoInspectionJob, job_id)

        with pytest.raises(video_inspection.ProtectedVideoResultsError):
            video_inspection.cleanup_job_results(db, job)

        assert db.query(Image).count() == 1
        assert db.query(Detection).count() == 1
        assert db.query(VideoJobFrame).count() == 1


def test_downstream_write_is_rejected_after_retry_claim(tmp_path, monkeypatch):
    private, _public = configure(monkeypatch, tmp_path)
    Session = make_session(); job_id = seed_job(Session, private)
    video_inspection.process_video_job(job_id, session_factory=Session, detector=lambda *_a, **_k: raw_detection())
    with Session() as db:
        job = db.get(VideoInspectionJob, job_id)
        job.status = "retrying"; db.commit()
        detection_id = db.query(Detection.id).first()[0]

        with pytest.raises(video_inspection.ProtectedVideoResultsError):
            video_inspection.lock_detection_for_downstream(db, detection_id)
