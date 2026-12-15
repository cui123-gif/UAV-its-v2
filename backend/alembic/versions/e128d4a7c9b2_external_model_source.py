"""Record the source of detections produced by optional ONNX models.

Revision ID: e128d4a7c9b2
Revises: 05d41f6a7109
"""
from alembic import op
import sqlalchemy as sa

revision = "e128d4a7c9b2"
down_revision = "05d41f6a7109"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("detections", sa.Column("source_model_id", sa.String(length=80), nullable=True))
    op.create_index("ix_detections_source_model_id", "detections", ["source_model_id"])


def downgrade() -> None:
    op.drop_index("ix_detections_source_model_id", table_name="detections")
    op.drop_column("detections", "source_model_id")
