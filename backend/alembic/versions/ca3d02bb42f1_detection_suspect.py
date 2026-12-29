"""Persist low confidence flags on production databases as well as dev."""
from alembic import op
import sqlalchemy as sa

revision = "ca3d02bb42f1"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade():
    # Some installations already received this column via the dev startup check.
    if "suspect" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("detections")}:
        op.add_column("detections", sa.Column("suspect", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("detections", "suspect")
