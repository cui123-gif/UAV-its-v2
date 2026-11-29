"""并发状态下同一任务/工单只允许一次流转成功，其余请求返回 409。"""
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from app.api import orders, tasks
from app.db import Base
from app.models import OrderEvent, Task, User, WorkOrder


def _session_factory(tmp_path, name):
    engine = create_engine(
        f"sqlite:///{tmp_path / name}",
        connect_args={"check_same_thread": False, "timeout": 5},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 100}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for obj in session.new:
            if hasattr(obj, "id") and getattr(obj, "id", None) is None:
                sequence["value"] += 1
                obj.id = sequence["value"]

    return Session


def _request(path):
    return Request({"type": "http", "method": "POST", "path": path,
                    "headers": [], "client": ("127.0.0.1", 12345)})


def test_concurrent_task_transition_only_one_wins(tmp_path, monkeypatch):
    Session = _session_factory(tmp_path, "task-state.db")
    with Session() as db:
        db.add(Task(id=1, code="T20260101001", name="并发验收任务", status="pending"))
        db.commit()

    original = tasks.assert_transition

    def slow_assert(current, action):
        next_status = original(current, action)
        time.sleep(0.3)
        return next_status

    monkeypatch.setattr(tasks, "assert_transition", slow_assert)
    user = SimpleNamespace(id=1, username="admin01", real_name="系统管理员", role="admin",
                           status="active", must_change_password=False)

    def transition():
        with Session() as db:
            try:
                tasks.transition(1, tasks.TransitionIn(action="start"),
                                 _request("/api/tasks/1/transition"), db, user)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(lambda _: transition(), range(2)))

    assert outcomes == [200, 409]
    with Session() as db:
        assert db.get(Task, 1).status == "running"


def test_concurrent_order_approval_creates_one_event(tmp_path, monkeypatch):
    Session = _session_factory(tmp_path, "order-state.db")
    with Session() as db:
        db.add(User(id=1, username="decision01", password_hash="unused",
                    real_name="王决策", role="decision"))
        db.add(WorkOrder(id=1, code="WO20260101001", title="并发审批工单",
                         status="pending", creator_id=1))
        db.commit()

    original = orders._perms_of

    def slow_perms(user):
        perms = original(user)
        time.sleep(0.3)
        return perms

    monkeypatch.setattr(orders, "_perms_of", slow_perms)
    user = SimpleNamespace(id=1, username="decision01", real_name="王决策", role="decision",
                           status="active", must_change_password=False)

    def approve():
        with Session() as db:
            try:
                orders.order_action(1, orders.ActionIn(action="approved", note="同意"),
                                    _request("/api/orders/1/action"), db, user)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(lambda _: approve(), range(2)))

    assert outcomes == [200, 409]
    with Session() as db:
        assert db.get(WorkOrder, 1).status == "approved"
        assert db.query(OrderEvent).filter(
            OrderEvent.order_id == 1, OrderEvent.event == "approved").count() == 1


@pytest.mark.parametrize("kind", ["task", "order"])
def test_state_and_events_roll_back_when_audit_insert_fails(tmp_path, kind):
    Session = _session_factory(tmp_path, "audit-failure.db")
    with Session() as db:
        user = User(id=1, username="decision", password_hash="unused", role="decision")
        db.add_all([
            user,
            Task(id=1, code="T1", name="audit rollback", status="pending"),
            WorkOrder(id=1, code="WO1", title="audit rollback", status="pending", creator_id=1),
        ])
        db.execute(text(
            "CREATE TRIGGER reject_audit BEFORE INSERT ON audit_logs "
            "BEGIN SELECT RAISE(ABORT, 'audit storage failure'); END"
        ))
        db.commit()
        with pytest.raises(IntegrityError, match="audit storage failure"):
            if kind == "task":
                tasks.transition(1, tasks.TransitionIn(action="start"),
                                 _request("/api/tasks/1/transition"), db, user)
            else:
                orders.order_action(1, orders.ActionIn(action="approved"),
                                    _request("/api/orders/1/action"), db, user)

    with Session() as db:
        assert db.get(Task, 1).status == "pending"
        assert db.get(WorkOrder, 1).status == "pending"
        assert db.query(OrderEvent).count() == 0
