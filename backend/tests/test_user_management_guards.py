from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from app.api import users
from app.db import Base
from app.models import User
from app.schemas.user import UserUpdate


def test_user_update_rejects_unknown_role_and_status():
    with pytest.raises(ValidationError):
        UserUpdate(role="superuser")
    with pytest.raises(ValidationError):
        UserUpdate(status="suspended")


def test_last_active_admin_cannot_be_demoted_or_deleted(monkeypatch):
    monkeypatch.setattr(users, "write_audit", lambda *_args, **_kwargs: None)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as db:
        db.add(User(id=1, username="admin", password_hash="unused", role="admin",
                    status="active"))
        db.commit()
        actor = SimpleNamespace(id=2, username="another-admin", role="admin")
        request = Request({"type": "http", "method": "PUT", "path": "/api/users/1",
                           "headers": []})

        with pytest.raises(HTTPException) as demote:
            users.update_user(1, UserUpdate(role="viewer"), request, db, actor)
        assert demote.value.status_code == 409
        with pytest.raises(HTTPException) as remove:
            users.delete_user(1, request, db, actor)
        assert remove.value.status_code == 409
        assert db.get(User, 1).role == "admin"
