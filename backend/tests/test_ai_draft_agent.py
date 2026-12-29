"""草稿确认与 Agent 编排集成测试。"""
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import ai
from app.core.deps import get_current_user
from app.db import Base, get_db
from app.models import Task, Detection, Assessment, Image


class StubLLM:
    calls = []
    def chat(self, messages, temperature, max_tokens):
        self.calls.append({"temperature": temperature})
        return "草稿内容"
    def chat_with_tools(self, messages, tools, temperature, max_tokens):
        return {"content": "草稿内容", "tool_calls": None}


def _build_client(monkeypatch, role="decision"):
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
    db.add(Image(id=10, task_id=1, filename="f.jpg", storage_path="f.jpg",
                 format="JPEG", size_bytes=50, width=640, height=480, checksum="x"))
    db.add(Detection(id=20, image_id=10, task_id=1, cls="B04", conf=0.8,
                     review_status="pending"))
    db.commit()
    user = SimpleNamespace(id=8, username=f"{role}01", role=role, status="active", must_change_password=False)
    app = FastAPI()
    app.include_router(ai.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    monkeypatch.setattr(ai, "settings", SimpleNamespace(
        llm_enabled=True, llm_api_key="secret", llm_model="deepseek-chat",
        ai_service_url="http://v.local", llm_base_url="http://llm.local",
        llm_timeout_seconds=40.0, redis_key_prefix="test",
        vlm_review_conf_min=0.25, vlm_review_conf_max=0.5,
        hard_example_retrain_threshold=50,
    ))
    monkeypatch.setattr(ai, "LLMClient", StubLLM)
    ai._rate_buckets.clear()
    StubLLM.calls.clear()
    return TestClient(app), db, user


def test_assessment_draft_persists_and_confirms_once(monkeypatch):
    client, db, user = _build_client(monkeypatch)
    detection = db.get(Detection, 20)
    detection.submission_status = "submitted"
    detection.review_status = "confirmed"
    detection.level = 3
    detection.conf = 0.85
    db.commit()

    response = client.post("/api/ai/assessment/draft", json={"detection_id": 20})
    assert response.status_code == 200
    draft_id = response.json()["draft_id"]
    db.expire_all()
    draft = db.get(Assessment, draft_id)
    assert draft.source == "draft"
    assert draft.assessor_id == user.id
    assert draft.detection_id == 20
    assert draft.to_dict()["risk_index"] == 7.9
    assert draft.to_dict()["dimensions"]["severity"] == 5
    assert draft.cause_analysis and draft.suggestion

    repeated = client.post("/api/ai/assessment/draft", json={"detection_id": 20})
    assert repeated.json()["draft_id"] == draft_id
    confirm = f"/api/ai/assessment/{draft_id}/confirm"
    assert client.post(confirm).status_code == 200
    assert client.post(confirm).status_code == 409
    assert client.post("/api/ai/assessment/draft", json={"detection_id": 20}).status_code == 409
    db.expire_all()
    assert db.query(Assessment).one().source == "auto"


def test_assessment_draft_respects_review_and_manual_assessment(monkeypatch):
    client, db, _ = _build_client(monkeypatch)
    detection = db.get(Detection, 20)
    detection.submission_status = "submitted"
    db.commit()
    path = "/api/ai/assessment/draft"
    assert client.post(path, json={"detection_id": 20}).status_code == 409
    assert db.query(Assessment).count() == 0
    detection.review_status = "confirmed"
    db.add(Assessment(detection_id=20, source="manual", level=4))
    db.commit()
    assert client.post(path, json={"detection_id": 20}).status_code == 409
    assert db.query(Assessment).one().source == "manual"


def test_report_draft_does_not_persist(monkeypatch):
    client, db, _u = _build_client(monkeypatch)
    monkeypatch.setattr(ai, "build_report_context", lambda _db, tid: {
        "summary": {"task_id": tid}, "detections": [], "orders": [],
        "truncated": {}, "level_guide": {},
    })
    resp = client.post("/api/ai/report/draft", json={"task_id": 1})
    assert resp.status_code == 200
    assert "草稿内容" in resp.json()["reply"]


def test_order_draft_does_not_persist(monkeypatch):
    client, db, _u = _build_client(monkeypatch)
    resp = client.post("/api/ai/order/draft", json={"detection_id": 20})
    assert resp.status_code == 200
    assert "草稿内容" in resp.json()["reply"]


def test_agent_tools_include_new_four(monkeypatch):
    tool_names = [t["function"]["name"] for t in ai.AGENT_TOOLS]
    assert "get_signed_image" in tool_names
    assert "export_report_draft" in tool_names
    assert "query_assessments" in tool_names
    assert "query_judgements" in tool_names


def test_agent_chat_max_five_rounds(monkeypatch):
    client, _db, _u = _build_client(monkeypatch)
    call_count = {"n": 0}

    class LoopLLM:
        def chat_with_tools(self, messages, tools, temperature, max_tokens):
            call_count["n"] += 1
            if call_count["n"] <= 5:
                return {"content": None, "tool_calls": [{
                    "id": str(call_count["n"]), "function": {
                        "name": "get_dashboard_stats", "arguments": "{}"}}]}
            return {"content": "done", "tool_calls": None}

    monkeypatch.setattr(ai, "LLMClient", LoopLLM)
    reply = ai._agent_chat(_db, [{"role": "user", "content": "test"}], 0.3, 1000)
    assert call_count["n"] == 5
    assert "超限" in reply
