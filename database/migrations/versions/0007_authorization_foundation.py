"""Add permission grants, authorization audit and revocable auth sessions."""

from alembic import op
import sqlalchemy as sa

revision = "0007_authorization_foundation"
down_revision = "0006_accounts_payable"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("permissions_version", sa.Integer(), nullable=False, server_default="1"))
        batch.create_unique_constraint("uq_users_company_id", ["company_id", "id"])

    op.create_table(
        "permission_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("permission_code", sa.String(100), nullable=False),
        sa.Column("granted_by_user_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"], name="fk_permission_grants_user"),
        sa.ForeignKeyConstraint(["company_id", "granted_by_user_id"], ["users.company_id", "users.id"], name="fk_permission_grants_granted_by"),
    )
    op.create_index("ix_permission_grants_company_id", "permission_grants", ["company_id"])
    op.create_index("ix_permission_grants_user_id", "permission_grants", ["user_id"])
    op.create_index(
        "uq_permission_grants_active", "permission_grants",
        ["company_id", "user_id", "permission_code"], unique=True,
        sqlite_where=sa.text("revoked_at IS NULL"),
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "auth_sessions",
        sa.Column("jti", sa.String(64), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("permissions_version", sa.Integer(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"], name="fk_auth_sessions_user"),
    )
    op.create_index("ix_auth_sessions_company_id", "auth_sessions", ["company_id"])
    op.create_index("ix_auth_sessions_company_user", "auth_sessions", ["company_id", "user_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "authorization_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("target_type", sa.String(80), nullable=False),
        sa.Column("target_id", sa.String(100), nullable=False),
        sa.Column("result", sa.String(12), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id", "actor_user_id"], ["users.company_id", "users.id"], name="fk_authorization_audit_actor"),
    )
    op.create_index("ix_authorization_audit_company_id", "authorization_audit", ["company_id"])
    op.create_index("ix_authorization_audit_company_time", "authorization_audit", ["company_id", "occurred_at"])


def downgrade():
    op.drop_index("ix_authorization_audit_company_time", table_name="authorization_audit")
    op.drop_index("ix_authorization_audit_company_id", table_name="authorization_audit")
    op.drop_table("authorization_audit")
    op.drop_index("ix_auth_sessions_expires_at", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_company_user", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_company_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("uq_permission_grants_active", table_name="permission_grants")
    op.drop_index("ix_permission_grants_user_id", table_name="permission_grants")
    op.drop_index("ix_permission_grants_company_id", table_name="permission_grants")
    op.drop_table("permission_grants")
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_company_id", type_="unique")
        batch.drop_column("permissions_version")
