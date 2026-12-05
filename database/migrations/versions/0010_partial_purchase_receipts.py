"""Add partial purchase receipts with branch and POS origin."""

from alembic import op
import sqlalchemy as sa

revision = "0010_partial_purchase_receipts"
down_revision = "0009_operational_record_context"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "uq_purchases_company_id",
        "purchases",
        ["company_id", "id"],
        unique=True,
    )
    op.create_index(
        "uq_purchase_items_company_purchase_id",
        "purchase_items",
        ["company_id", "purchase_id", "id"],
        unique=True,
    )

    op.create_table(
        "purchase_receipts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(80), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("pos_id", sa.Integer(), nullable=True),
        sa.Column("received_by", sa.String(80), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.ForeignKeyConstraint(
            ["company_id", "purchase_id"],
            ["purchases.company_id", "purchases.id"],
            name="fk_purchase_receipts_purchase",
        ),
        sa.ForeignKeyConstraint(
            ["company_id", "branch_id", "pos_id"],
            ["point_of_sales.company_id", "point_of_sales.branch_id", "point_of_sales.id"],
            name="fk_purchase_receipts_operational_pos",
        ),
        sa.UniqueConstraint(
            "company_id", "id", "purchase_id",
            name="uq_purchase_receipts_company_id_purchase",
        ),
        sa.UniqueConstraint(
            "company_id", "idempotency_key",
            name="uq_purchase_receipts_company_idempotency",
        ),
        sa.CheckConstraint(
            "(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)",
            name="ck_purchase_receipts_operational_scope",
        ),
    )
    op.create_index("ix_purchase_receipts_company_id", "purchase_receipts", ["company_id"])
    op.create_index("ix_purchase_receipts_purchase_id", "purchase_receipts", ["purchase_id"])
    op.create_index("ix_purchase_receipts_branch_id", "purchase_receipts", ["branch_id"])
    op.create_index("ix_purchase_receipts_pos_id", "purchase_receipts", ["pos_id"])
    op.create_index(
        "ix_purchase_receipts_company_purchase",
        "purchase_receipts",
        ["company_id", "purchase_id"],
    )
    op.create_index(
        "ix_purchase_receipts_company_branch_pos",
        "purchase_receipts",
        ["company_id", "branch_id", "pos_id"],
    )

    op.create_table(
        "purchase_receipt_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.String(64), nullable=False),
        sa.Column("receipt_id", sa.Integer(), nullable=False),
        sa.Column("purchase_id", sa.Integer(), nullable=False),
        sa.Column("purchase_item_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(14, 4), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id", "receipt_id", "purchase_id"],
            ["purchase_receipts.company_id", "purchase_receipts.id", "purchase_receipts.purchase_id"],
            name="fk_purchase_receipt_items_receipt",
        ),
        sa.ForeignKeyConstraint(
            ["company_id", "purchase_id", "purchase_item_id"],
            ["purchase_items.company_id", "purchase_items.purchase_id", "purchase_items.id"],
            name="fk_purchase_receipt_items_purchase_item",
        ),
        sa.UniqueConstraint(
            "company_id", "receipt_id", "purchase_item_id",
            name="uq_purchase_receipt_items_line",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_purchase_receipt_items_quantity_positive"),
    )
    op.create_index("ix_purchase_receipt_items_company_id", "purchase_receipt_items", ["company_id"])
    op.create_index("ix_purchase_receipt_items_receipt_id", "purchase_receipt_items", ["receipt_id"])
    op.create_index("ix_purchase_receipt_items_purchase_id", "purchase_receipt_items", ["purchase_id"])
    op.create_index("ix_purchase_receipt_items_purchase_item_id", "purchase_receipt_items", ["purchase_item_id"])
    op.create_index(
        "ix_purchase_receipt_items_company_purchase",
        "purchase_receipt_items",
        ["company_id", "purchase_id"],
    )


    # Preserve fully received legacy purchases as unassigned receipt records.
    op.execute(
        """
        INSERT INTO purchase_receipts
            (company_id, purchase_id, idempotency_key, branch_id, pos_id, received_by, received_at, notes)
        SELECT
            company_id,
            id,
            'LEGACY_PURCHASE:' || CAST(id AS VARCHAR(20)),
            NULL,
            NULL,
            COALESCE(received_by, 'LEGACY_UNASSIGNED'),
            COALESCE(received_at, created_at),
            'Recebimento legado sem filial ou PDV identificados'
        FROM purchases
        WHERE status = 'RECEIVED'
        """
    )
    op.execute(
        """
        INSERT INTO purchase_receipt_items
            (company_id, receipt_id, purchase_id, purchase_item_id, quantity, unit_cost)
        SELECT
            receipt.company_id,
            receipt.id,
            item.purchase_id,
            item.id,
            item.quantity,
            item.unit_cost
        FROM purchase_receipts AS receipt
        JOIN purchase_items AS item
          ON item.company_id = receipt.company_id
         AND item.purchase_id = receipt.purchase_id
        WHERE receipt.notes = 'Recebimento legado sem filial ou PDV identificados'
        """
    )


def downgrade():
    op.drop_index("ix_purchase_receipt_items_company_purchase", table_name="purchase_receipt_items")
    op.drop_index("ix_purchase_receipt_items_purchase_item_id", table_name="purchase_receipt_items")
    op.drop_index("ix_purchase_receipt_items_purchase_id", table_name="purchase_receipt_items")
    op.drop_index("ix_purchase_receipt_items_receipt_id", table_name="purchase_receipt_items")
    op.drop_index("ix_purchase_receipt_items_company_id", table_name="purchase_receipt_items")
    op.drop_table("purchase_receipt_items")

    op.drop_index("ix_purchase_receipts_company_branch_pos", table_name="purchase_receipts")
    op.drop_index("ix_purchase_receipts_company_purchase", table_name="purchase_receipts")
    op.drop_index("ix_purchase_receipts_pos_id", table_name="purchase_receipts")
    op.drop_index("ix_purchase_receipts_branch_id", table_name="purchase_receipts")
    op.drop_index("ix_purchase_receipts_purchase_id", table_name="purchase_receipts")
    op.drop_index("ix_purchase_receipts_company_id", table_name="purchase_receipts")
    op.drop_table("purchase_receipts")

    op.drop_index("uq_purchase_items_company_purchase_id", table_name="purchase_items")
    op.drop_index("uq_purchases_company_id", table_name="purchases")
