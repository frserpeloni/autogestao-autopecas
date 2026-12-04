"""Audit and controlled editing/cancellation of open purchases."""
from alembic import op
import sqlalchemy as sa

revision = "0004_purchase_audit"
down_revision = "0003_purchases"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "purchase_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("actor", sa.String(80), nullable=False),
        sa.Column("before_data", sa.JSON(), nullable=True),
        sa.Column("after_data", sa.JSON(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_purchase_audit_company_id", "purchase_audit", ["company_id"])
    op.create_index("ix_purchase_audit_purchase_id", "purchase_audit", ["purchase_id"])

def downgrade():
    op.drop_index("ix_purchase_audit_purchase_id", table_name="purchase_audit")
    op.drop_index("ix_purchase_audit_company_id", table_name="purchase_audit")
    op.drop_table("purchase_audit")
