"""Add POS sales, payments and cash register controls."""
from alembic import op
import sqlalchemy as sa

revision = "0005_pos_cash"
down_revision = "0004_purchase_audit"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("products", sa.Column("sale_price", sa.Numeric(14, 2), nullable=False, server_default="0.00"))
    op.add_column("users", sa.Column("discount_limit_pct", sa.Numeric(5, 2), nullable=False, server_default="0.00"))

    op.create_table(
        "cash_registers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="OPEN"),
        sa.Column("opening_float", sa.Numeric(14, 2), nullable=False),
        sa.Column("opened_by", sa.String(80), nullable=False),
        sa.Column("closed_by", sa.String(80), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_cash_registers_company_id", "cash_registers", ["company_id"])
    op.create_index("uq_cash_registers_one_open_per_company", "cash_registers", ["company_id"], unique=True, sqlite_where=sa.text("status = 'OPEN'"), postgresql_where=sa.text("status = 'OPEN'"))

    op.create_table(
        "cash_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("register_id", sa.Integer(), nullable=False),
        sa.Column("movement_type", sa.String(12), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("notes", sa.String(300), nullable=True),
        sa.Column("actor", sa.String(80), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cash_movements_company_id", "cash_movements", ["company_id"])
    op.create_index("ix_cash_movements_register_id", "cash_movements", ["register_id"])

    op.create_table(
        "sales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("register_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(80), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="COMPLETED"),
        sa.Column("operator", sa.String(80), nullable=False),
        sa.Column("subtotal", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount_total", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("total", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount_authorizer", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("company_id", "idempotency_key", name="uq_sales_company_idempotency"),
    )
    op.create_index("ix_sales_company_id", "sales", ["company_id"])
    op.create_index("ix_sales_register_id", "sales", ["register_id"])

    op.create_table(
        "sale_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("sale_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("sku", sa.String(80), nullable=False),
        sa.Column("description", sa.String(240), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount", sa.Numeric(14, 2), nullable=False, server_default="0.00"),
        sa.Column("line_total", sa.Numeric(14, 2), nullable=False),
    )
    op.create_index("ix_sale_items_company_id", "sale_items", ["company_id"])
    op.create_index("ix_sale_items_sale_id", "sale_items", ["sale_id"])
    op.create_index("ix_sale_items_product_id", "sale_items", ["product_id"])

    op.create_table(
        "sale_payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("sale_id", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(12), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("machine", sa.String(80), nullable=True),
    )
    op.create_index("ix_sale_payments_company_id", "sale_payments", ["company_id"])
    op.create_index("ix_sale_payments_sale_id", "sale_payments", ["sale_id"])

def downgrade():
    op.drop_index("ix_sale_payments_sale_id", table_name="sale_payments")
    op.drop_index("ix_sale_payments_company_id", table_name="sale_payments")
    op.drop_table("sale_payments")
    op.drop_index("ix_sale_items_product_id", table_name="sale_items")
    op.drop_index("ix_sale_items_sale_id", table_name="sale_items")
    op.drop_index("ix_sale_items_company_id", table_name="sale_items")
    op.drop_table("sale_items")
    op.drop_index("ix_sales_register_id", table_name="sales")
    op.drop_index("ix_sales_company_id", table_name="sales")
    op.drop_table("sales")
    op.drop_index("ix_cash_movements_register_id", table_name="cash_movements")
    op.drop_index("ix_cash_movements_company_id", table_name="cash_movements")
    op.drop_table("cash_movements")
    op.drop_index("uq_cash_registers_one_open_per_company", table_name="cash_registers")
    op.drop_index("ix_cash_registers_company_id", table_name="cash_registers")
    op.drop_table("cash_registers")
    op.drop_column("users", "discount_limit_pct")
    op.drop_column("products", "sale_price")
