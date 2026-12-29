"""Explicit inspection result handoff; preserve previously published results."""
from alembic import op
import sqlalchemy as sa

revision = "da17c9a10201"
down_revision = "ca3d02bb42f1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "review_submissions",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("scope_id", sa.BigInteger(), nullable=False),
        sa.Column("submitted_by", sa.BigInteger()),
        sa.Column("detection_ids", sa.Text(), nullable=False),
        sa.Column("evidence_refs", sa.Text(), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("empty_reviewed_by", sa.BigInteger()),
        sa.Column("empty_reviewed_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_review_submissions_scope_id", "review_submissions", ["scope_id"])
    op.add_column("detections", sa.Column("submission_status", sa.String(20), nullable=False, server_default="legacy"))
    op.add_column("detections", sa.Column("submission_batch_id", sa.BigInteger()))
    op.add_column("detections", sa.Column("submitted_by", sa.BigInteger()))
    op.add_column("detections", sa.Column("submitted_at", sa.DateTime()))
    op.add_column("detections", sa.Column("return_reason", sa.String(500)))
    for name in ("submission_status", "submission_batch_id"):
        op.create_index("ix_detections_" + name, "detections", [name])


def downgrade():
    for name in ("submission_status", "submission_batch_id"):
        op.drop_index("ix_detections_" + name, table_name="detections")
    for name in ("return_reason", "submitted_at", "submitted_by", "submission_batch_id", "submission_status"):
        op.drop_column("detections", name)
    op.drop_table("review_submissions")
