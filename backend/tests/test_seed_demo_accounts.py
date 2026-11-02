from types import SimpleNamespace

from app import seed
from app.seed import seed_demo_accounts


class FakeDb:
    def __init__(self, existing): self.existing = existing; self.added = []; self.commits = 0
    def scalar(self, _query): return self.existing
    def add(self, value): self.added.append(value)
    def commit(self): self.commits += 1


def test_existing_demo_account_is_never_reenabled_or_reauthorized():
    existing = SimpleNamespace(username="demo_admin01", role="viewer", status="disabled",
                               must_change_password=True, password_hash="existing")
    db = FakeDb(existing)

    seed_demo_accounts(db, {"admin": {"username": "demo_admin01", "real_name": "演示管理员"}})

    assert existing.role == "viewer"
    assert existing.status == "disabled"
    assert existing.must_change_password is True
    assert existing.password_hash == "existing"
    assert db.added == []


def test_new_demo_account_uses_configured_password(monkeypatch):
    db = FakeDb(None)
    monkeypatch.setattr(seed, "hash_password", lambda value: f"hashed:{value}")

    seed_demo_accounts(
        db,
        {"operator": {
            "username": "operator01", "real_name": "张巡检",
            "password_setting": "demo_operator_password",
        }},
        passwords={"operator": "Operator#2026!beta"},
    )

    assert len(db.added) == 1
    assert db.added[0].password_hash == "hashed:Operator#2026!beta"
    assert db.added[0].must_change_password is False
