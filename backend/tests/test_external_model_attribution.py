import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import system
from app.core.security import create_access_token
from app.db import get_db
from app.models import AuditLog, Detection, Image, ModelVersion, User
from app.services.detect_pipeline import save_detections
from test_state_concurrency import _session_factory

SHA_A = "a" * 64
SHA_B = "b" * 64


@pytest.fixture
def model_api(tmp_path, monkeypatch):
    sessions = _session_factory(tmp_path, "model-ledger.db")
    with sessions() as db:
        db.add_all([
            User(id=1, username="admin", password_hash="unused", role="admin"),
            User(id=2, username="viewer", password_hash="unused", role="viewer"),
        ])
        db.commit()
    runtime = {"model_loaded": True, "model": {"sha256": SHA_A}}
    monkeypatch.setattr(system.ai_client, "health", lambda: runtime)
    app = FastAPI()
    app.include_router(system.router, prefix="/api")

    def database():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = database
    with TestClient(app) as client:
        yield client, sessions, runtime


def _auth(user_id, role):
    return {"Authorization": f"Bearer {create_access_token(user_id, role)}"}


def _register(client, version, digest):
    response = client.post("/api/models", headers=_auth(1, "admin"), json={
        "name": "road", "version": version, "artifact_sha256": digest,
    })
    assert response.status_code == 200
    return response.json()["id"]


def test_release_verifies_runtime_and_audits_permission_and_mismatch(model_api):
    client, sessions, runtime = model_api
    model_a = _register(client, "A", SHA_A.upper())
    model_b = _register(client, "B", SHA_B)
    url = f"/api/models/{model_b}/activate"
    admin = _auth(1, "admin")

    assert client.post(url).status_code == 401
    assert client.post(url, headers=_auth(2, "viewer")).status_code == 403
    assert client.post(f"/api/models/{model_a}/activate", headers=admin).status_code == 200
    assert client.post(url, headers=admin).status_code == 409
    with sessions() as db:
        assert db.query(ModelVersion.id).filter_by(is_active=1).scalar() == model_a
        assert db.query(AuditLog).filter_by(username="viewer", result="denied").count() == 1

    runtime["model"]["sha256"] = SHA_B
    assert client.post(url, headers=admin).status_code == 200
    with sessions() as db:
        assert db.query(ModelVersion.id).filter_by(is_active=1).scalar() == model_b
        entry = db.query(AuditLog).filter_by(action="model:activate", result="success").order_by(
            AuditLog.id.desc()).first()
        assert json.loads(entry.detail)["previous_sha256"] == SHA_A
        assert json.loads(entry.detail)["artifact_sha256"] == SHA_B
        assert db.query(AuditLog).filter_by(action="model:activate", result="failure").count() == 1
    assert client.post("/api/models", headers=admin, json={
        "name": "duplicate", "version": "1", "artifact_sha256": SHA_B,
    }).status_code == 409


def test_detection_uses_inference_digest_even_after_release_changes(model_api):
    client, sessions, runtime = model_api
    model_a = _register(client, "A", SHA_A)
    model_b = _register(client, "B", SHA_B)
    runtime["model"]["sha256"] = SHA_B
    assert client.post(f"/api/models/{model_b}/activate", headers=_auth(1, "admin")).status_code == 200

    with sessions() as db:
        image = Image(id=22, filename="sample.jpg", storage_path="sample.jpg", format="JPEG", size_bytes=20)
        db.add(image)
        detection = {"cls": "pothole", "conf": 0.8, "bbox": [0.1, 0.1, 0.2, 0.2]}
        save_detections(db, image, [
            {**detection, "model_sha256": SHA_A},
            {**detection, "model_sha256": SHA_B, "model_id": "optional"},
            {**detection, "model_sha256": "c" * 64, "model_id": "unregistered"},
            detection,
        ])
        rows = db.query(Detection).order_by(Detection.id).all()
        assert [row.model_version_id for row in rows] == [model_a, model_b, None, None]
        assert [row.to_dict()["source_model_sha256"] for row in rows] == [
            SHA_A, SHA_B, "c" * 64, None]
        assert rows[1].source_model_id == "optional"
