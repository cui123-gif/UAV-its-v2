"""列表接口分页契约：显式分页返回信封，不传参数保持旧数组。"""
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import base, orders, system, tasks, users
from app.core.deps import get_current_user
from app.db import Base, get_db
from app.models import AuditLog, Road, Task, User, WorkOrder


def build_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 0}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for row in session.new:
            if hasattr(row, "id") and getattr(row, "id", None) is None:
                sequence["value"] += 1
                row.id = sequence["value"]

    db = Session()
    db.add_all([Road(id=i, code=f"R{i:03d}", name=f"路段 {i}") for i in range(1, 26)])
    db.add_all([Task(id=i, code=f"T{i:05d}", name=f"任务 {i}", status="pending")
                for i in range(1, 26)])
    db.add_all([WorkOrder(id=i, code=f"WO{i:05d}", title=f"工单 {i}", status="pending",
                          detection_id=None) for i in range(1, 26)])
    db.add_all([User(id=i, username=f"user{i:03d}", password_hash="x", role="operator")
                for i in range(1, 26)])
    db.add(User(id=99, username="admin99", password_hash="x", role="admin"))
    db.add_all([AuditLog(id=i, username="admin99", action="login", result="success",
                         created_at="2026-11-26 10:00:00") for i in range(1, 31)])
    db.commit()

    user = SimpleNamespace(id=99, username="admin99", real_name="系统管理员", role="admin",
                           status="active", must_change_password=False)
    app = FastAPI()
    for module in (base, tasks, orders, users, system):
        app.include_router(module.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_paginated_lists_return_envelope_and_legacy_arrays_stay_compatible():
    client = build_client()

    road_page = client.get("/api/roads", params={"page": 2, "page_size": 10}).json()
    assert (road_page["total"], road_page["page"], road_page["page_size"], road_page["pages"]) == \
        (25, 2, 10, 3)
    assert [item["id"] for item in road_page["items"]] == list(range(11, 21))
    assert road_page["items"][0]["code"] == "R011"
    assert road_page["items"][0]["route_count"] == 0
    assert len(client.get("/api/roads").json()) == 25

    task_page = client.get("/api/tasks", params={"page": 1, "page_size": 20}).json()
    assert task_page["total"] == 25 and len(task_page["items"]) == 20 and task_page["pages"] == 2
    assert len(client.get("/api/tasks").json()) == 25

    order_page = client.get("/api/orders", params={"page": 1, "page_size": 5}).json()
    assert order_page["total"] == 25 and len(order_page["items"]) == 5 and order_page["pages"] == 5
    assert len(client.get("/api/orders").json()) == 25


def test_paginated_admin_lists_and_parameter_validation():
    client = build_client()

    user_page = client.get("/api/users", params={"page": 1, "page_size": 20}).json()
    assert user_page["total"] == 26 and len(user_page["items"]) == 20 and user_page["pages"] == 2

    log_page = client.get("/api/logs", params={"page": 2, "page_size": 20}).json()
    assert log_page["total"] == 30 and len(log_page["items"]) == 10 and log_page["pages"] == 2

    assert client.get("/api/roads", params={"page": 0}).status_code == 422
    assert client.get("/api/roads", params={"page_size": 101}).status_code == 422
    assert client.get("/api/roads", params={"page": "abc"}).status_code == 422