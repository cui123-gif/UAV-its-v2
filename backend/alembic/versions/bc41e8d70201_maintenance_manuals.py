"""Add persisted, reviewed maintenance manuals.

Revision ID: bc41e8d70201
Revises: da17c9a10201
"""
from alembic import op
import sqlalchemy as sa

revision = "bc41e8d70201"
down_revision = "da17c9a10201"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "maintenance_manuals",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("detection_id", sa.BigInteger(), sa.ForeignKey("detections.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("review_id", sa.BigInteger(), sa.ForeignKey("reviews.id", ondelete="SET NULL")),
        sa.Column("order_id", sa.BigInteger(), sa.ForeignKey("work_orders.id", ondelete="RESTRICT"), unique=True),
        sa.Column("snapshot", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("generated_by", sa.BigInteger()),
        sa.Column("submitted_by", sa.BigInteger()),
        sa.Column("submitted_at", sa.DateTime()),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_maintenance_manuals_detection_id", "maintenance_manuals", ["detection_id"])


def downgrade():
    op.drop_table("maintenance_manuals")
