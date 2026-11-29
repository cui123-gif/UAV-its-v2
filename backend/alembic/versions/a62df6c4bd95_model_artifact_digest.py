"""Record verified model weights in the ledger and on new detections.

Revision ID: a62df6c4bd95
Revises: e128d4a7c9b2
"""
from alembic import op
import sqlalchemy as sa

revision = "a62df6c4bd95"
down_revision = "e128d4a7c9b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("model_versions", sa.Column("artifact_sha256", sa.String(64), nullable=True))
    op.create_index("ix_model_versions_artifact_sha256", "model_versions",
                    ["artifact_sha256"], unique=True)
    op.add_column("detections", sa.Column("source_model_sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("detections", "source_model_sha256")
    op.drop_index("ix_model_versions_artifact_sha256", table_name="model_versions")
    op.drop_column("model_versions", "artifact_sha256")
