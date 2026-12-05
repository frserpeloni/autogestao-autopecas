"""Store the reason when an authorized user closes another employee's cash register."""

from alembic import op
import sqlalchemy as sa

revision = "0011_cash_close_authorization"
down_revision = "0010_partial_purchase_receipts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("cash_registers", sa.Column("close_reason", sa.String(500), nullable=True))


def downgrade():
    op.drop_column("cash_registers", "close_reason")
