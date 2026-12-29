"""Public health contract tests."""

from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.api import diagnostics
from app.core.deps import get_current_user
from app.db import Base, get_db


def test_workflow_list_routes_are_registered_on_main_application():
    client = TestClient(main.app)
    for path in ("/api/reviews/submissions", "/api/maintenance-manuals/candidates"):
        assert "get" in main.app.openapi()["paths"][path]
        assert client.get(path).status_code == 401


def test_reviewer_workflow_lists_return_empty_pages_not_404(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    def session():
        with Session() as db:
            yield db

    monkeypatch.setitem(main.app.dependency_overrides, get_db, session)
    monkeypatch.setitem(main.app.dependency_overrides, get_current_user,
                        lambda: SimpleNamespace(id=1, role="reviewer"))
    try:
        client = TestClient(main.app)
        for path in ("/api/reviews/submissions", "/api/maintenance-manuals/candidates"):
            response = client.get(path, params={"page": 1, "page_size": 20})
            assert response.status_code == 200, response.text
            assert response.json()["items"] == []
            assert response.json()["total"] == 0
    finally:
        engine.dispose()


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


def test_readiness_reports_database_outage_without_failing_liveness(monkeypatch):
    def unavailable():
        raise OperationalError("SELECT 1", None, RuntimeError("internal connection details"))

    monkeypatch.setattr(diagnostics, "SessionLocal", unavailable)
    client = TestClient(main.app)
    assert client.get("/api/health/live").status_code == 200
    ready = client.get("/api/health/ready")
    assert ready.status_code == 503
    assert ready.json() == {"ok": False, "database": "unavailable"}
    assert len(ready.headers["X-Request-ID"]) == 32
