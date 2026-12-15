from types import SimpleNamespace
import warnings

from fastapi import FastAPI
warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient` is deprecated")
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import detections, video_inspections
from app.services import video_inspection
from app.core.deps import get_current_user
from app.db import Base, get_db
from app.models import Detection, Image, Review, Task, VideoInspectionJob, VideoJobFrame


def build_client(tmp_path, monkeypatch, role="operator"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 100}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                sequence["value"] += 1; obj.id = sequence["value"]

    db = Session()
    db.add(Task(id=1, code="TASK-001", name="真实视频任务", status="running", image_count=0)); db.commit()
    user = SimpleNamespace(id=8, username=f"{role}01", role=role, status="active", must_change_password=False)
    queued = []
    monkeypatch.setattr(video_inspections, "submit_video_job", lambda job_id: queued.append(job_id))
    monkeypatch.setattr(video_inspections.video_storage, "settings", SimpleNamespace(
        video_private_path=tmp_path, video_max_mb=10,
    ))
    app = FastAPI(); app.include_router(video_inspections.router, prefix="/api")
    app.include_router(detections.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), db, queued


def test_upload_video_returns_persisted_queued_job_after_commit(tmp_path, monkeypatch):
    client, db, queued = build_client(tmp_path, monkeypatch)

    response = client.post("/api/video-inspections", data={"task_id": 1, "sample_interval_seconds": 2},
                           files={"file": ("flight.mp4", b"real-video", "video/mp4")})

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "queued"
    assert payload["task_id"] == 1
    assert queued == [payload["id"]]
    assert db.get(VideoInspectionJob, payload["id"]).checksum


def test_upload_image_returns_persisted_queued_job(tmp_path, monkeypatch):
    client, db, queued = build_client(tmp_path, monkeypatch)

    response = client.post("/api/video-inspections", data={"task_id": 1},
                           files={"file": ("road.png", b"real-image", "image/png")})

    assert response.status_code == 202
    payload = response.json()
    assert payload["format"] == "PNG"
    assert payload["status"] == "queued"
    assert queued == [payload["id"]]
    assert db.get(VideoInspectionJob, payload["id"]).storage_path.endswith(".png")


def test_upload_rejects_missing_task_and_invalid_media(tmp_path, monkeypatch):
    client, _db, queued = build_client(tmp_path, monkeypatch)

    missing = client.post("/api/video-inspections", data={"task_id": 999},
                          files={"file": ("flight.mp4", b"video", "video/mp4")})
    invalid = client.post("/api/video-inspections", data={"task_id": 1},
                          files={"file": ("flight.gif", b"image", "image/gif")})

    assert missing.status_code == 404
    assert invalid.status_code == 400
    assert queued == []


def test_duplicate_upload_creates_independent_jobs_and_keeps_both_videos(tmp_path, monkeypatch):
    client, db, queued = build_client(tmp_path, monkeypatch)
    request = dict(data={"task_id": 1}, files={"file": ("same.mp4", b"same-video", "video/mp4")})
    first = client.post("/api/video-inspections", **request)
    second = client.post("/api/video-inspections", **request)

    assert first.status_code == 202
    assert second.status_code == 202
    first_job = db.get(VideoInspectionJob, first.json()["id"])
    second_job = db.get(VideoInspectionJob, second.json()["id"])
    assert first_job.id != second_job.id
    assert first_job.checksum == second_job.checksum
    assert first_job.storage_path != second_job.storage_path
    assert len([p for p in tmp_path.rglob("*.mp4")]) == 2
    assert queued == [first_job.id, second_job.id]


def test_all_roles_can_read_structured_positive_frame_results(tmp_path, monkeypatch):
    client, db, _queued = build_client(tmp_path, monkeypatch, role="viewer")
    job = VideoInspectionJob(id=2, task_id=1, filename="flight.mp4", storage_path="private.mp4",
        video_format="MP4", size_bytes=10, checksum="sha", status="completed",
        progress_percent=100, sample_interval_seconds=2, result_image_ids="[3]")
    image = Image(id=3, task_id=1, filename="frame.jpg", storage_path="TASK/frame.jpg",
        format="JPEG", size_bytes=10, width=100, height=80, detect_status="detected",
        meta_raw='{"video_job_id": 2, "track_ids": {"4": 7}}')
    detection = Detection(id=4, image_id=3, task_id=1, cls="surface_damage", conf=.9,
        bbox_x=.1, bbox_y=.2, bbox_w=.3, bbox_h=.2, level=2, review_status="pending")
    frame = VideoJobFrame(id=5, job_id=2, image_id=3, frame_index=20, timestamp_ms=2000)
    db.add_all([job, image, detection, frame]); db.commit()

    listed = client.get("/api/video-inspections")
    detail = client.get("/api/video-inspections/2")

    assert listed.status_code == 200 and listed.json()[0]["id"] == 2
    assert detail.status_code == 200
    result = detail.json()["results"][0]
    assert result["frame_index"] == 20
    assert result["image"]["id"] == 3
    assert result["detections"][0]["cls"] == "surface_damage"
    assert result["detections"][0]["track_id"] == 7
    assert client.get("/api/detections/4").json()["track_id"] == 7


def test_completed_job_returns_authenticated_annotated_video(tmp_path, monkeypatch):
    client, db, _queued = build_client(tmp_path, monkeypatch, role="viewer")
    monkeypatch.setattr(video_inspection, "settings", SimpleNamespace(video_private_path=tmp_path))
    job = VideoInspectionJob(id=2, task_id=1, filename="flight.mp4", storage_path="flight.mp4",
        video_format="MP4", size_bytes=10, checksum="sha", status="completed",
        progress_percent=100, sample_interval_seconds=2)
    db.add(job); db.commit()
    (tmp_path / "flight-annotated.mp4").write_bytes(b"video-result")

    detail = client.get("/api/video-inspections/2")
    video = client.get("/api/video-inspections/2/annotated-video")

    assert detail.json()["annotated_video_url"] == "/api/video-inspections/2/annotated-video"
    assert video.status_code == 200
    assert video.headers["content-type"] == "video/mp4"
    assert video.content == b"video-result"


def test_retry_requires_write_permission_and_failed_state(tmp_path, monkeypatch):
    viewer, db, _queued = build_client(tmp_path, monkeypatch, role="viewer")
    db.add(VideoInspectionJob(id=2, task_id=1, filename="flight.mp4", storage_path="private.mp4",
        video_format="MP4", size_bytes=10, checksum="sha", status="failed",
        progress_percent=30, sample_interval_seconds=2, error_message="offline")); db.commit()
    assert viewer.post("/api/video-inspections/2/retry").status_code == 403

    viewer.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=8, username="operator01", role="operator", status="active", must_change_password=False)
    monkeypatch.setattr(video_inspections, "cleanup_job_results", lambda _db, job: setattr(job, "progress_percent", 0))
    queued = []
    monkeypatch.setattr(video_inspections, "submit_video_job", lambda job_id: queued.append(job_id))
    retried = viewer.post("/api/video-inspections/2/retry")
    assert retried.status_code == 202
    assert retried.json()["status"] == "queued"
    assert queued == [2]
    db.get(VideoInspectionJob, 2).status = "completed"; db.commit()
    assert viewer.post("/api/video-inspections/2/retry").status_code == 409


def test_retry_refuses_to_delete_manually_reviewed_results(tmp_path, monkeypatch):
    client, db, _queued = build_client(tmp_path, monkeypatch, role="operator")
    job = VideoInspectionJob(id=2, task_id=1, filename="flight.mp4", storage_path="private.mp4",
        video_format="MP4", size_bytes=10, checksum="sha", status="failed",
        progress_percent=30, sample_interval_seconds=2, error_message="offline")
    image = Image(id=3, task_id=1, filename="frame.jpg", storage_path="TASK/frame.jpg",
        format="JPEG", size_bytes=10, width=100, height=80, detect_status="detected")
    detection = Detection(id=4, image_id=3, task_id=1, cls="surface_damage", conf=.9,
        bbox_x=.1, bbox_y=.2, bbox_w=.3, bbox_h=.2, level=2, review_status="confirmed")
    frame = VideoJobFrame(id=5, job_id=2, image_id=3, frame_index=20, timestamp_ms=2000)
    review = Review(id=6, detection_id=4, action="confirm", comment="现场确认")
    db.add_all([job, image, detection, frame, review]); db.commit()

    response = client.post("/api/video-inspections/2/retry")

    assert response.status_code == 409
    db.expire_all()
    assert db.get(VideoInspectionJob, 2).status == "failed"
    assert db.get(Image, 3) is not None
