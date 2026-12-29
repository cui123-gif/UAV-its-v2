from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api import auth
from app.core.config import Settings
from app.schemas.auth import DemoLoginIn, LoginIn


def make_request():
    return Request({"type": "http", "method": "POST", "path": "/api/auth/demo-login",
                    "headers": [], "client": ("127.0.0.1", 12345)})


class FakeQuery:
    def __init__(self, user):
        self.user = user

    def filter(self, *_args):
        return self

    def first(self):
        return self.user


class FakeDb:
    def __init__(self, user):
        self.user = user
        self.added = []
        self.commits = 0

    def query(self, _model):
        return FakeQuery(self.user)

    def add(self, value):
        self.added.append(value)

    def commit(self):
        self.commits += 1


@pytest.mark.parametrize(
    ("env", "enabled", "expected"),
    [("dev", True, True), ("demo", True, True), ("prod", True, False),
     ("staging", True, False), ("dev", False, False)],
)
def test_demo_login_availability_requires_safe_environment(env, enabled, expected):
    production_credentials = ({
        "jwt_secret": "test-only-secret-0123456789-0123456789",
        "database_url": "mysql+pymysql://app:strongpass@mysql:3306/uav_its",
    } if env == "prod" else {})
    settings = Settings(app_env=env, demo_login_enabled=enabled,
                        _env_file=None, **production_credentials)
    assert settings.demo_login_available is expected


def test_demo_login_issues_tokens_for_fixed_role_account(monkeypatch):
    user = SimpleNamespace(id=21, username="operator01", role="operator", status="active",
                           must_change_password=False, last_login_at=None)
    db = FakeDb(user)
    audit = []
    monkeypatch.setattr(auth, "settings", SimpleNamespace(
        demo_login_available=True, jwt_access_expire_min=120,
        jwt_refresh_expire_days=7,
    ))
    monkeypatch.setattr(auth, "_issue_tokens", lambda *_args: ("access", "refresh"))
    monkeypatch.setattr(auth, "write_audit", lambda *args, **kwargs: audit.append(args[2]))

    result = auth.demo_login(DemoLoginIn(role="operator"), make_request(), db)

    assert result.access_token == "access"
    assert result.refresh_token == "refresh"
    assert user.last_login_at is not None
    assert db.commits == 1
    assert audit == ["demo_login"]


@pytest.mark.parametrize("reason", ["missing", "disabled", "wrong_role", "must_change"])
def test_demo_login_rejects_invalid_demo_account_without_detail(monkeypatch, reason):
    users = {
        "missing": None,
        "disabled": SimpleNamespace(username="operator01", role="operator", status="disabled", must_change_password=False),
        "wrong_role": SimpleNamespace(username="operator01", role="admin", status="active", must_change_password=False),
        "must_change": SimpleNamespace(username="operator01", role="operator", status="active", must_change_password=True),
    }
    monkeypatch.setattr(auth, "settings", SimpleNamespace(demo_login_available=True))

    with pytest.raises(HTTPException) as exc:
        auth.demo_login(DemoLoginIn(role="operator"), make_request(), FakeDb(users[reason]))

    assert exc.value.status_code == 404
    assert exc.value.detail == "演示登录不可用"


def test_demo_login_is_hidden_when_capability_disabled(monkeypatch):
    monkeypatch.setattr(auth, "settings", SimpleNamespace(demo_login_available=False))

    with pytest.raises(HTTPException) as exc:
        auth.demo_login(DemoLoginIn(role="viewer"), make_request(), FakeDb(None))

    assert exc.value.status_code == 404


def test_settings_exposes_distinct_role_passwords_without_defaults():
    empty = Settings(_env_file=None)
    assert empty.demo_passwords == {}

    configured = Settings(
        demo_admin_password="Admin#2026!alpha",
        demo_operator_password="Operator#2026!beta",
        demo_reviewer_password="Reviewer#2026!gamma",
        demo_decision_password="Decision#2026!delta",
        demo_viewer_password="Viewer#2026!epsilon",
        _env_file=None,
    )

    assert configured.demo_passwords == {
        "admin": "Admin#2026!alpha",
        "operator": "Operator#2026!beta",
        "reviewer": "Reviewer#2026!gamma",
        "decision": "Decision#2026!delta",
        "viewer": "Viewer#2026!epsilon",
    }


def test_demo_account_can_use_password_login_and_keep_multiple_sessions(monkeypatch):
    user = SimpleNamespace(id=22, username="operator01", role="operator", status="active",
                           must_change_password=False, last_login_at=None, password_hash="hash")
    db = FakeDb(user)
    monkeypatch.setattr(auth, "settings", SimpleNamespace(
        jwt_access_expire_min=120, jwt_refresh_expire_days=7,
    ))
    monkeypatch.setattr(auth, "verify_password", lambda password, _hash: password == "Operator#2026!beta")
    monkeypatch.setattr(auth, "create_access_token", lambda *_args: "access")
    refreshes = iter(("refresh-one", "refresh-two"))
    monkeypatch.setattr(auth, "new_refresh_token", lambda: next(refreshes))
    monkeypatch.setattr(auth, "sha256_hex", lambda value: f"hashed:{value}")
    monkeypatch.setattr(auth, "write_audit", lambda *_args, **_kwargs: None)

    first = auth.login(LoginIn(username="operator01", password="Operator#2026!beta"), make_request(), db)
    second = auth.login(LoginIn(username="operator01", password="Operator#2026!beta"), make_request(), db)

    assert first.refresh_token == "refresh-one"
    assert second.refresh_token == "refresh-two"
    assert [token.token_hash for token in db.added] == ["hashed:refresh-one", "hashed:refresh-two"]
