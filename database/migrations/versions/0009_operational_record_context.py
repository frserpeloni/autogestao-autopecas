"""Attach operational branch and POS context to commercial records."""

from alembic import op
import sqlalchemy as sa

revision = "0009_operational_record_context"
down_revision = "0008_company_branch_pos"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("point_of_sales") as batch:
        batch.create_unique_constraint(
            "uq_point_of_sales_company_branch_id",
            ["company_id", "branch_id", "id"],
        )

    op.drop_index("uq_cash_registers_one_open_per_company", table_name="cash_registers")

    with op.batch_alter_table("cash_registers") as batch:
        batch.add_column(sa.Column("branch_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("pos_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_cash_registers_operational_pos",
            "point_of_sales",
            ["company_id", "branch_id", "pos_id"],
            ["company_id", "branch_id", "id"],
        )
        batch.create_check_constraint(
            "ck_cash_registers_operational_scope",
            "(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)",
        )

    op.create_index("ix_cash_registers_branch_id", "cash_registers", ["branch_id"])
    op.create_index("ix_cash_registers_pos_id", "cash_registers", ["pos_id"])
    op.create_index("ix_cash_registers_company_branch_pos", "cash_registers", ["company_id", "branch_id", "pos_id"])
    op.create_index(
        "uq_cash_registers_one_open_per_company_legacy",
        "cash_registers",
        ["company_id"],
        unique=True,
        sqlite_where=sa.text("status = 'OPEN' AND pos_id IS NULL"),
        postgresql_where=sa.text("status = 'OPEN' AND pos_id IS NULL"),
    )
    op.create_index(
        "uq_cash_registers_one_open_per_pos",
        "cash_registers",
        ["company_id", "pos_id"],
        unique=True,
        sqlite_where=sa.text("status = 'OPEN' AND pos_id IS NOT NULL"),
        postgresql_where=sa.text("status = 'OPEN' AND pos_id IS NOT NULL"),
    )

    with op.batch_alter_table("sales") as batch:
        batch.add_column(sa.Column("branch_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("pos_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_sales_operational_pos",
            "point_of_sales",
            ["company_id", "branch_id", "pos_id"],
            ["company_id", "branch_id", "id"],
        )
        batch.create_check_constraint(
            "ck_sales_operational_scope",
            "(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)",
        )

    op.create_index("ix_sales_branch_id", "sales", ["branch_id"])
    op.create_index("ix_sales_pos_id", "sales", ["pos_id"])
    op.create_index("ix_sales_company_branch_pos_created_at", "sales", ["company_id", "branch_id", "pos_id", "created_at"])

    with op.batch_alter_table("inventory_movements") as batch:
        batch.add_column(sa.Column("branch_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("pos_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_inventory_movements_operational_pos",
            "point_of_sales",
            ["company_id", "branch_id", "pos_id"],
            ["company_id", "branch_id", "id"],
        )
        batch.create_check_constraint(
            "ck_inventory_movements_operational_scope",
            "(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)",
        )

    op.create_index("ix_inventory_movements_branch_id", "inventory_movements", ["branch_id"])
    op.create_index("ix_inventory_movements_pos_id", "inventory_movements", ["pos_id"])
    op.create_index(
        "ix_inventory_movements_company_branch_pos",
        "inventory_movements",
        ["company_id", "branch_id", "pos_id"],
    )


def downgrade():
    op.drop_index("ix_inventory_movements_company_branch_pos", table_name="inventory_movements")
    op.drop_index("ix_inventory_movements_pos_id", table_name="inventory_movements")
    op.drop_index("ix_inventory_movements_branch_id", table_name="inventory_movements")
    with op.batch_alter_table("inventory_movements") as batch:
        batch.drop_constraint("ck_inventory_movements_operational_scope", type_="check")
        batch.drop_constraint("fk_inventory_movements_operational_pos", type_="foreignkey")
        batch.drop_column("pos_id")
        batch.drop_column("branch_id")

    op.drop_index("ix_sales_company_branch_pos_created_at", table_name="sales")
    op.drop_index("ix_sales_pos_id", table_name="sales")
    op.drop_index("ix_sales_branch_id", table_name="sales")
    with op.batch_alter_table("sales") as batch:
        batch.drop_constraint("ck_sales_operational_scope", type_="check")
        batch.drop_constraint("fk_sales_operational_pos", type_="foreignkey")
        batch.drop_column("pos_id")
        batch.drop_column("branch_id")

    op.drop_index("uq_cash_registers_one_open_per_pos", table_name="cash_registers")
    op.drop_index("uq_cash_registers_one_open_per_company_legacy", table_name="cash_registers")
    op.drop_index("ix_cash_registers_company_branch_pos", table_name="cash_registers")
    op.drop_index("ix_cash_registers_pos_id", table_name="cash_registers")
    op.drop_index("ix_cash_registers_branch_id", table_name="cash_registers")
    with op.batch_alter_table("cash_registers") as batch:
        batch.drop_constraint("ck_cash_registers_operational_scope", type_="check")
        batch.drop_constraint("fk_cash_registers_operational_pos", type_="foreignkey")
        batch.drop_column("pos_id")
        batch.drop_column("branch_id")
    with op.batch_alter_table("point_of_sales") as batch:
        batch.drop_constraint("uq_point_of_sales_company_branch_id", type_="unique")
    op.create_index(
        "uq_cash_registers_one_open_per_company",
        "cash_registers",
        ["company_id"],
        unique=True,
        sqlite_where=sa.text("status = 'OPEN'"),
        postgresql_where=sa.text("status = 'OPEN'"),
    )
