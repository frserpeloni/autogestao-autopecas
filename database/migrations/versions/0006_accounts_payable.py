"""Add manually managed accounts payable titles."""
from alembic import op
import sqlalchemy as sa

revision = "0006_accounts_payable"
down_revision = "0005_pos_cash"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "accounts_payable",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("supplier_name", sa.String(160), nullable=False),
        sa.Column("description", sa.String(240), nullable=False),
        sa.Column("document_number", sa.String(80), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="OPEN"),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_method", sa.String(40), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_by", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_by", sa.String(80), nullable=True),
    )
    op.create_index("ix_accounts_payable_company_id", "accounts_payable", ["company_id"])
    op.create_index("ix_accounts_payable_supplier_id", "accounts_payable", ["supplier_id"])
    op.create_index("ix_accounts_payable_due_date", "accounts_payable", ["due_date"])

def downgrade():
    op.drop_index("ix_accounts_payable_due_date", table_name="accounts_payable")
    op.drop_index("ix_accounts_payable_supplier_id", table_name="accounts_payable")
    op.drop_index("ix_accounts_payable_company_id", table_name="accounts_payable")
    op.drop_table("accounts_payable")
