"""Initial Autogestao schema, tolerates an existing development products table."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "users" not in tables:
        op.create_table("users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company_id", sa.String(64), nullable=False),
            sa.Column("username", sa.String(80), nullable=False),
            sa.Column("password_hash", sa.String(256), nullable=False),
            sa.Column("role", sa.String(30), nullable=False, server_default="operator"),
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("company_id", "username", name="uq_users_company_username"))
        op.create_index("ix_users_company_id", "users", ["company_id"])

    if "products" not in tables:
        op.create_table("products",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company_id", sa.String(64), nullable=False),
            sa.Column("sku", sa.String(80), nullable=False),
            sa.Column("barcode", sa.String(32)),
            sa.Column("description", sa.String(240), nullable=False),
            sa.Column("brand", sa.String(120)),
            sa.Column("manufacturer_code", sa.String(100)),
            sa.Column("oem_code", sa.String(100)),
            sa.Column("category", sa.String(100)),
            sa.Column("subcategory", sa.String(100)),
            sa.Column("unit", sa.String(12), nullable=False, server_default="UN"),
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("company_id", "sku", name="uq_products_company_sku"))
        op.create_index("ix_products_company_id", "products", ["company_id"])
        op.create_index("ix_products_barcode", "products", ["barcode"])
        op.create_index("ix_products_description", "products", ["description"])
    else:
        columns = {c["name"] for c in sa.inspect(bind).get_columns("products")}
        if "category" not in columns:
            op.add_column("products", sa.Column("category", sa.String(100), nullable=True))
        if "subcategory" not in columns:
            op.add_column("products", sa.Column("subcategory", sa.String(100), nullable=True))

    tables = sa.inspect(bind).get_table_names()
    if "vehicle_applications" not in tables:
        op.create_table("vehicle_applications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company_id", sa.String(64), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("vehicle_make", sa.String(80), nullable=False),
            sa.Column("vehicle_model", sa.String(100), nullable=False),
            sa.Column("year_start", sa.Integer()),
            sa.Column("year_end", sa.Integer()),
            sa.Column("engine", sa.String(100)),
            sa.Column("notes", sa.String(500)))
        op.create_index("ix_vehicle_applications_company_id", "vehicle_applications", ["company_id"])
        op.create_index("ix_vehicle_applications_product_id", "vehicle_applications", ["product_id"])

def downgrade():
    op.drop_table("vehicle_applications")
    op.drop_table("users")
