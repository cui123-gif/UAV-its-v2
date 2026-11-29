from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app import seed
from app.api import auth
from app.core.config import Settings
from app.db import Base
from app.models import Task, User
from app.schemas.auth import LoginIn


def test_production_rejects_development_jwt_secret():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(app_env="prod", _env_file=None)


def test_production_accepts_explicit_strong_secret():
    configured = Settings(app_env="prod", jwt_secret="a" * 48,
                          database_url="mysql+pymysql://app:strongpass@mysql:3306/uav_its",
                          _env_file=None)
    assert configured.app_env == "prod"


def test_empty_production_database_requires_admin_bootstrap_password(monkeypatch):
    monkeypatch.setattr(seed, "settings", SimpleNamespace(
        app_env="prod", bootstrap_admin_password="", demo_login_available=False,
    ))

    class EmptyDb:
        def scalar(self, _query):
            return None

    with pytest.raises(RuntimeError, match="BOOTSTRAP_ADMIN_PASSWORD"):
        seed.seed(EmptyDb())


def test_empty_database_bootstraps_admin_then_allows_first_task(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    sequence = {"value": 0}

    @event.listens_for(Session, "before_flush")
    def assign_ids(session, _ctx, _instances):
        for row in session.new:
            if hasattr(row, "id") and row.id is None:
                sequence["value"] += 1
                row.id = sequence["value"]

    monkeypatch.setattr(seed, "settings", SimpleNamespace(
        app_env="prod", bootstrap_admin_password="InitialPassword2026",
        demo_login_available=False, image_max_mb=50,
    ))
    with Session() as db:
        seed.seed(db)
        user = db.query(User).filter(User.username == "admin").one()
        response = auth.login(LoginIn(username="admin", password="InitialPassword2026"),
                              Request({"type": "http", "method": "POST", "path": "/api/auth/login",
                                       "headers": [], "client": ("127.0.0.1", 12345)}), db)
        assert response.access_token
        assert user.must_change_password is True
        db.add(Task(code="T-FIRST", name="首个巡检任务", status="pending"))
        db.commit()
        assert db.query(Task).count() == 1
