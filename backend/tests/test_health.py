"""Public health contract tests."""

from app.main import health


def test_health_exposes_demo_login_capability():
    payload = health()

    assert payload["ok"] is True
    assert payload["service"] == "uav-its-backend"
    assert payload["capabilities"]["demo_login"] is False
