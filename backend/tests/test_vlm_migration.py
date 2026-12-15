"""Alembic 迁移可逆性测试。"""
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from alembic import op as _real_op


@pytest.fixture(autouse=True)
def _restore_alembic_op():
    yield
    import alembic
    alembic.op = _real_op


def _load_migration_module():
    """Load the migration module with a fresh mocked alembic.op injected."""
    import alembic
    op = MagicMock()
    alembic.op = op
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "f1a2b3c4d5e6_vlm_cognition_tables.py"
    spec = importlib.util.spec_from_file_location("vlm_migration_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_migration_file_exists_and_chains_correctly():
    module = _load_migration_module()
    assert module.revision == "f1a2b3c4d5e6"
    assert module.down_revision == "a62df6c4bd95"
    assert module.upgrade is not None
    assert module.downgrade is not None


def test_migration_upgrade_creates_three_tables():
    module = _load_migration_module()
    module.upgrade()
    op = module.op

    created_tables = [call.args[0] for call in op.create_table.call_args_list]
    assert "ai_judgement_candidates" in created_tables
    assert "ai_judgements" in created_tables
    assert "hard_examples" in created_tables

    added_columns = [call.args[0] for call in op.add_column.call_args_list]
    assert "model_versions" in added_columns

    batch_tables = [call.args[0] for call in op.batch_alter_table.call_args_list]
    assert "assessments" in batch_tables
    batch_op = op.batch_alter_table.return_value.__enter__.return_value
    assert batch_op.alter_column.called


def test_migration_downgrade_drops_in_reverse():
    module = _load_migration_module()
    module.downgrade()
    op = module.op

    dropped_tables = [call.args[0] for call in op.drop_table.call_args_list]
    assert "hard_examples" in dropped_tables
    assert "ai_judgements" in dropped_tables
    assert "ai_judgement_candidates" in dropped_tables
    assert dropped_tables.index("hard_examples") < dropped_tables.index("ai_judgements")
    assert dropped_tables.index("ai_judgements") < dropped_tables.index("ai_judgement_candidates")