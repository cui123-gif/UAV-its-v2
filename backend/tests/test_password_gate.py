from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core import deps


class FakeDb:
    def __init__(self, user): self.user = user
    def get(self, _model, _pk): return self.user


def request(path):
    return Request({"type": "http", "method": "GET", "path": path,
                    "headers": [(b"authorization", b"Bearer token")]})


def test_must_change_password_blocks_business_api(monkeypatch):
    user = SimpleNamespace(status="active", must_change_password=True)
    monkeypatch.setattr(deps, "decode_access_token", lambda _token: {"sub": "1"})

    with pytest.raises(HTTPException) as exc:
        deps.get_current_user(request("/api/tasks"), FakeDb(user))

    assert exc.value.status_code == 403
    assert exc.value.detail == "请先修改初始密码"


@pytest.mark.parametrize("path", ["/api/auth/me", "/api/auth/password", "/api/auth/logout"])
def test_must_change_password_allows_account_recovery_paths(monkeypatch, path):
    user = SimpleNamespace(status="active", must_change_password=True)
    monkeypatch.setattr(deps, "decode_access_token", lambda _token: {"sub": "1"})
    assert deps.get_current_user(request(path), FakeDb(user)) is user
