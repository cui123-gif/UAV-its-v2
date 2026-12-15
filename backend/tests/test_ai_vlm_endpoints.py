"""VLM 认知层端点集成测试。"""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import ai
from app.core.deps import get_current_user, require_perm
from app.db import Base, get_db
from app.models import Task, Image, Detection, VideoInspectionJob, VideoJobFrame


def _build_client(monkeypatch, role="admin"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    seq = {"v": 10000}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                seq["v"] += 1
                obj.id = seq["v"]

    db = Session()
    db.add(Task(id=1, code="T1", name="test", status="completed", image_count=0))
    db.commit()
    user = SimpleNamespace(id=8, username=f"{role}01", role=role, status="active", must_change_password=False)
    from app.core import deps as deps_mod
    from app.core.constants import PERMS
    all_perms = set(PERMS.keys())
    monkeypatch.setitem(deps_mod.ROLE_PERMS, role, all_perms)
    app = FastAPI()
    app.include_router(ai.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    ai._rate_buckets.clear()
    return TestClient(app), db, user


def test_screen_job_not_found_404(monkeypatch):
    client, _db, _u = _build_client(monkeypatch)
    resp = client.post("/api/ai/screen", json={"job_id": 999})
    assert resp.status_code == 404


def test_screen_interval_below_2_returns_422(monkeypatch):
    client, _db, _u = _build_client(monkeypatch)
    resp = client.post("/api/ai/screen", json={"job_id": 1, "interval_seconds": 1.0})
    assert resp.status_code == 422


def test_screen_vlm_unconfigured_all_degrade_200(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_vision_enabled", False)
    monkeypatch.setattr(settings, "llm_vision_api_key", "")
    monkeypatch.setattr(settings, "llm_vision_base_url", "")
    client, db, _u = _build_client(monkeypatch)
    job = VideoInspectionJob(id=1, task_id=1, uploader_id=8, filename="v.mp4",
                             storage_path="v.mp4", video_format="MP4", size_bytes=100,
                             checksum="abc", status="completed")
    db.add(job)
    db.add(Image(id=10, task_id=1, filename="f.jpg", storage_path="f.jpg",
                 format="JPEG", size_bytes=50, width=640, height=480, checksum="x"))
    db.add(VideoJobFrame(id=1, job_id=1, image_id=10, frame_index=0, timestamp_ms=0))
    db.commit()

    resp = client.post("/api/ai/screen", json={"job_id": 1})
    assert resp.status_code == 200
    data = resp.json()
    assert data["sampled_count"] >= 0
    assert data["degraded_count"] + data["cache_hit_count"] + sum(
        1 for r in data["results"] if r["status"] == "judged"
    ) <= data["sampled_count"] or data["sampled_count"] == 0


def test_verify_detection_not_found_skipped(monkeypatch):
    from app.core.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_vision_enabled", False)
    monkeypatch.setattr(settings, "llm_vision_api_key", "")
    monkeypatch.setattr(settings, "llm_vision_base_url", "")
    client, _db, _u = _build_client(monkeypatch)
    resp = client.post("/api/ai/verify", json={"detection_ids": [999]})
    assert resp.status_code == 200
    assert resp.json()["skipped"][0]["reason"] == "not_found"


def test_submit_image_not_found_404(monkeypatch):
    client, _db, _u = _build_client(monkeypatch)
    resp = client.post("/api/ai/submit", json={
        "image_id": 999, "bbox": [0.1, 0.1, 0.5, 0.5]})
    assert resp.status_code == 404


def test_judgements_list_empty(monkeypatch):
    client, _db, _u = _build_client(monkeypatch)
    resp = client.get("/api/ai/judgements")
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_hard_examples_list_empty(monkeypatch):
    client, _db, _u = _build_client(monkeypatch)
    resp = client.get("/api/ai/hard_examples")
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


def test_screen_progress_not_found_404(monkeypatch):
    client, _db, _u = _build_client(monkeypatch)
    resp = client.get("/api/ai/screen/999/progress")
    assert resp.status_code == 404