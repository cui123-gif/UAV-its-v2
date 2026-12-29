"""Store vendor, payload and service details for the device fleet."""
from alembic import op
import sqlalchemy as sa

revision = "e7c41a9b2036"
down_revision = "bc41e8d70201"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("devices") as batch:
        batch.add_column(sa.Column("manufacturer", sa.String(60)))
        batch.add_column(sa.Column("payload", sa.String(100)))
        batch.add_column(sa.Column("firmware_version", sa.String(60)))
        batch.add_column(sa.Column("keeper", sa.String(60)))
        batch.add_column(sa.Column("maintenance_cycle_days", sa.Integer()))


def downgrade():
    with op.batch_alter_table("devices") as batch:
        batch.drop_column("maintenance_cycle_days")
        batch.drop_column("keeper")
        batch.drop_column("firmware_version")
        batch.drop_column("payload")
        batch.drop_column("manufacturer")
