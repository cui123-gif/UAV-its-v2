"""Refresh tokens must have exactly one successful consumer."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import time

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from app.api import auth
from app.db import Base
from app.models import RefreshToken, User
from app.schemas.auth import RefreshIn


def test_concurrent_refresh_replay_only_succeeds_once(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'refresh.db'}",
        connect_args={"check_same_thread": False, "timeout": 5},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as db:
        db.add(User(id=1, username="refresh-user", password_hash="unused", role="operator"))
        db.add(RefreshToken(id=2, user_id=1, token_hash=auth.sha256_hex("original"),
                            expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        db.commit()

    def slow_issue(_db, _user, _ip):
        time.sleep(0.2)
        return "new-access", "new-refresh"

    monkeypatch.setattr(auth, "_issue_tokens", slow_issue)
    request = Request({"type": "http", "method": "POST", "path": "/api/auth/refresh",
                       "headers": [], "client": ("127.0.0.1", 12345)})

    def consume():
        with Session() as db:
            try:
                auth.refresh(RefreshIn(refresh_token="original"), request, db)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(lambda _: consume(), range(2)))
    assert outcomes == [200, 401]
