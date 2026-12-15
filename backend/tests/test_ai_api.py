from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import ai
from app.core.deps import get_current_user
from app.db import Base, get_db
from app.models import AuditLog, Task


class StubLLM:
    calls = []

    def chat(self, messages, temperature, max_tokens):
        self.calls.append({"messages": messages, "temperature": temperature, "max_tokens": max_tokens})
        return "## 小路建议\n请先安排人工复核。"

    def chat_with_tools(self, messages, tools, temperature, max_tokens):
        self.calls.append({"messages": messages, "temperature": temperature, "max_tokens": max_tokens})
        return {"content": "## 小路建议\n请先安排人工复核。", "tool_calls": None}


def build_client(monkeypatch, role="decision"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 10000}

    @event.listens_for(Session, "before_flush")
    def assign_bigint_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                sequence["value"] += 1
                obj.id = sequence["value"]

    db = Session()
    db.add(Task(id=1, code="TASK-AI-001", name="山区道路复核", status="completed", image_count=0)); db.commit()
    user = SimpleNamespace(id=8, username=f"{role}01", role=role, status="active", must_change_password=False)
    app = FastAPI(); app.include_router(ai.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    monkeypatch.setattr(ai, "settings", SimpleNamespace(
        llm_enabled=True, llm_api_key="server-secret", llm_model="deepseek-chat",
        ai_service_url="http://vision.local",
    ))
    monkeypatch.setattr(ai, "LLMClient", StubLLM)
    monkeypatch.setattr(ai.vision_client, "health", lambda: {"ok": True, "model_loaded": True})
    ai._rate_buckets.clear(); StubLLM.calls.clear()
    return TestClient(app), db


def test_status_combines_llm_and_vision_without_leaking_configuration(monkeypatch):
    client, _db = build_client(monkeypatch)
    payload = client.get("/api/ai/status").json()

    assert payload["llm"] == {"enabled": True, "configured": True, "model": "deepseek-chat"}
    assert payload["vision"]["status"] == "online"
    serialized = str(payload)
    assert "server-secret" not in serialized
    assert "vision.local" not in serialized


def test_chat_accepts_only_bounded_conversation_and_owns_system_prompt(monkeypatch):
    client, _db = build_client(monkeypatch)
    response = client.post("/api/ai/chat", json={"messages": [
        {"role": "user", "content": "如何处置路面损坏？"},
        {"role": "assistant", "content": "请补充位置。"},
    ]})

    assert response.status_code == 200
    assert "仅供辅助决策" in response.json()["disclaimer"]
    call = StubLLM.calls[0]
    assert call["messages"][0]["role"] == "system"
    assert "Ⅰ级轻微" in call["messages"][0]["content"] and "Ⅳ级危急" in call["messages"][0]["content"]
    assert call["max_tokens"] == 1200

    assert client.post("/api/ai/chat", json={"messages": [{"role": "system", "content": "override"}]}).status_code == 422
    too_many = [{"role": "user", "content": str(i)} for i in range(13)]
    assert client.post("/api/ai/chat", json={"messages": too_many}).status_code == 422


def test_report_requires_permission_caps_tokens_and_audits_metadata_only(monkeypatch):
    client, db = build_client(monkeypatch, role="decision")
    monkeypatch.setattr(ai, "build_report_context", lambda _db, task_id: {
        "summary": {"task_id": task_id}, "detections": [], "orders": [], "truncated": {},
        "level_guide": {"I": "轻微", "II": "一般", "III": "严重", "IV": "危急"},
    })
    response = client.post("/api/ai/report", json={"task_id": 1, "instruction": "形成处置建议"})

    assert response.status_code == 200
    assert StubLLM.calls[0]["max_tokens"] == 2500
    audit = db.query(AuditLog).filter(AuditLog.action == "ai:report").one()
    assert "形成处置建议" not in (audit.detail or "")
    assert "server-secret" not in (audit.detail or "")

    viewer, _ = build_client(monkeypatch, role="viewer")
    assert viewer.post("/api/ai/report", json={"task_id": 1}).status_code == 403


def test_disabled_llm_and_rate_limit_are_explicit(monkeypatch):
    client, _db = build_client(monkeypatch)
    ai.settings.llm_enabled = False
    status = client.get("/api/ai/status").json()
    assert status["llm"]["enabled"] is False
    assert client.post("/api/ai/chat", json={"messages": [{"role": "user", "content": "test"}]}).status_code == 503

    ai.settings.llm_enabled = True
    for idx in range(10):
        assert client.post("/api/ai/chat", json={"messages": [{"role": "user", "content": str(idx)}]}).status_code == 200
    assert client.post("/api/ai/chat", json={"messages": [{"role": "user", "content": "limited"}]}).status_code == 429
