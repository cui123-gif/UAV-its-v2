"""空库必须能由版本化迁移一次建齐 17 张业务表，并可回滚。"""
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[1]
EXPECTED_TABLES = {
    "users", "refresh_tokens", "roads", "devices", "flight_routes", "tasks", "images",
    "detections", "reviews", "assessments", "video_inspection_jobs", "video_job_frames",
    "work_orders", "order_events", "model_versions", "sys_params", "audit_logs",
    "ai_judgements", "ai_judgement_candidates", "hard_examples", "review_submissions", "maintenance_manuals",
}


def _tables(path: Path) -> set[str]:
    with sqlite3.connect(path) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
        ).fetchall()
    return {name for (name,) in rows}


def test_initial_migration_creates_and_drops_full_schema(tmp_path, monkeypatch):
    database = tmp_path / "migration.db"
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", f"sqlite:///{database.as_posix()}")
    config = Config(str(BACKEND_DIR / "alembic.ini"))

    command.upgrade(config, "head")
    assert _tables(database) == EXPECTED_TABLES
    with sqlite3.connect(database) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        assert "suspect" in {row[1] for row in connection.execute("PRAGMA table_info(detections)")}
        user_columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
        device_columns = {row[1] for row in connection.execute("PRAGMA table_info(devices)")}
    assert version and version[0]
    assert {"username", "role", "status", "must_change_password"} <= user_columns
    assert {"manufacturer", "payload", "firmware_version", "keeper", "maintenance_cycle_days"} <= device_columns

    command.downgrade(config, "base")
    assert _tables(database) == set()


def test_model_digest_migration_preserves_legacy_rows(tmp_path, monkeypatch):
    database = tmp_path / "upgrade.db"
    monkeypatch.setenv("ALEMBIC_DATABASE_URL", f"sqlite:///{database.as_posix()}")
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(config, "e128d4a7c9b2")
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO model_versions (id, name, version, is_active) VALUES (1, 'old', 'v1', 1)")
        connection.execute(
            "INSERT INTO detections (id, image_id, model_version_id, cls) VALUES (2, 1, 1, 'pothole')"
        )

    command.upgrade(config, "head")
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT id, is_active, artifact_sha256 FROM model_versions").fetchone() == (1, 1, None)
        assert connection.execute("SELECT id, model_version_id, source_model_sha256 FROM detections").fetchone() == (2, 1, None)
