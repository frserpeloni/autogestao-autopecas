"""Add idempotent pending manual sales for DIVERSOS reconciliation."""

from alembic import op
import sqlalchemy as sa

revision = "0012_manual_sales_reconciliation"
down_revision = "0011_cash_close_authorization"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "manual_sales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("pos_id", sa.Integer(), nullable=True),
        sa.Column("register_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(80), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING_IDENTIFICATION"),
        sa.Column("operator", sa.String(80), nullable=False),
        sa.Column("identified_items", sa.JSON(), nullable=True),
        sa.Column("reconciliation_reason", sa.String(500), nullable=True),
        sa.Column("reconciled_by", sa.String(80), nullable=True),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("company_id", "idempotency_key", name="uq_manual_sales_company_idempotency"),
        sa.ForeignKeyConstraint(
            ["company_id", "branch_id", "pos_id"],
            ["point_of_sales.company_id", "point_of_sales.branch_id", "point_of_sales.id"],
            name="fk_manual_sales_operational_pos",
        ),
        sa.CheckConstraint(
            "(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)",
            name="ck_manual_sales_operational_scope",
        ),
        sa.CheckConstraint("amount > 0", name="ck_manual_sales_amount_positive"),
    )
    op.create_index("ix_manual_sales_company_register_status", "manual_sales",
                    ["company_id", "register_id", "status"])
    op.create_index("ix_manual_sales_company_id", "manual_sales", ["company_id"])


def downgrade():
    op.drop_index("ix_manual_sales_company_id", table_name="manual_sales")
    op.drop_index("ix_manual_sales_company_register_status", table_name="manual_sales")
    op.drop_table("manual_sales")
