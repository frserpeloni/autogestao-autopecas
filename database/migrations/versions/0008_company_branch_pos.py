"""Add company, branch, POS and user branch scope tables."""

from alembic import op
import sqlalchemy as sa

revision = "0008_company_branch_pos"
down_revision = "0007_authorization_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "companies",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(
        "INSERT INTO companies (id, display_name, active, created_at) "
        "SELECT DISTINCT company_id, company_id, TRUE, CURRENT_TIMESTAMP FROM users"
    )

    op.create_table(
        "branches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_branches_company"),
        sa.UniqueConstraint("company_id", "id", name="uq_branches_company_id"),
        sa.UniqueConstraint("company_id", "code", name="uq_branches_company_code"),
    )
    op.create_index("ix_branches_company_id", "branches", ["company_id"])

    op.create_table(
        "point_of_sales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id", "branch_id"], ["branches.company_id", "branches.id"],
            name="fk_point_of_sales_branch",
        ),
        sa.UniqueConstraint("company_id", "id", name="uq_point_of_sales_company_id"),
        sa.UniqueConstraint("company_id", "branch_id", "code", name="uq_point_of_sales_branch_code"),
    )
    op.create_index("ix_point_of_sales_company_id", "point_of_sales", ["company_id"])
    op.create_index("ix_point_of_sales_branch_id", "point_of_sales", ["branch_id"])

    op.create_table(
        "user_branch_access",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("granted_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["company_id", "user_id"], ["users.company_id", "users.id"],
            name="fk_user_branch_access_user",
        ),
        sa.ForeignKeyConstraint(
            ["company_id", "branch_id"], ["branches.company_id", "branches.id"],
            name="fk_user_branch_access_branch",
        ),
        sa.ForeignKeyConstraint(
            ["company_id", "granted_by_user_id"], ["users.company_id", "users.id"],
            name="fk_user_branch_access_granted_by",
        ),
        sa.ForeignKeyConstraint(
            ["company_id", "revoked_by_user_id"], ["users.company_id", "users.id"],
            name="fk_user_branch_access_revoked_by",
        ),
    )
    op.create_index("uq_user_branch_access_active", "user_branch_access", ["company_id", "user_id", "branch_id"], unique=True, sqlite_where=sa.text("revoked_at IS NULL"), postgresql_where=sa.text("revoked_at IS NULL"))
    op.create_index("ix_user_branch_access_company_id", "user_branch_access", ["company_id"])
    op.create_index("ix_user_branch_access_company_user", "user_branch_access", ["company_id", "user_id"])


def downgrade():
    op.drop_index("ix_user_branch_access_company_user", table_name="user_branch_access")
    op.drop_index("uq_user_branch_access_active", table_name="user_branch_access")
    op.drop_index("ix_user_branch_access_company_id", table_name="user_branch_access")
    op.drop_table("user_branch_access")
    op.drop_index("ix_point_of_sales_branch_id", table_name="point_of_sales")
    op.drop_index("ix_point_of_sales_company_id", table_name="point_of_sales")
    op.drop_table("point_of_sales")
    op.drop_index("ix_branches_company_id", table_name="branches")
    op.drop_table("branches")
    op.drop_table("companies")
