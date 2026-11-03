"""Public health contract tests."""

from types import SimpleNamespace

from app import main


def test_health_exposes_demo_login_capability(monkeypatch):
    monkeypatch.setattr(
        main,
        "settings",
        SimpleNamespace(app_env="test", demo_login_available=False),
    )

    payload = main.health()

    assert payload["ok"] is True
    assert payload["service"] == "uav-its-backend"
    assert payload["capabilities"]["demo_login"] is False
