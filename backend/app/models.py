from datetime import date, datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKeyConstraint, Index, Integer, JSON, Numeric, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.database import Base

class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("company_id", "username", name="uq_users_company_username"), UniqueConstraint("company_id", "id", name="uq_users_company_id"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="operator")
    discount_limit_pct: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    permissions_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("company_id", "sku", name="uq_products_company_sku"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    description: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    manufacturer_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    oem_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    subcategory: Mapped[str | None] = mapped_column(String(100), nullable=True)
    unit: Mapped[str] = mapped_column(String(12), nullable=False, default="UN")
    sale_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class VehicleApplication(Base):
    __tablename__ = "vehicle_applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    vehicle_make: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_model: Mapped[str] = mapped_column(String(100), nullable=False)
    year_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    engine: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)

class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "branch_id", "pos_id"], ["point_of_sales.company_id", "point_of_sales.branch_id", "point_of_sales.id"], name="fk_inventory_movements_operational_pos"),
        CheckConstraint("(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)", name="ck_inventory_movements_operational_scope"),
        Index("ix_inventory_movements_company_branch_pos", "company_id", "branch_id", "pos_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    pos_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    product_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(3), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    unit_cost: Mapped[float | None] = mapped_column(Numeric(14, 4), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_suppliers_company_name"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    document: Mapped[str | None] = mapped_column(String(24), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class Purchase(Base):
    __tablename__ = "purchases"
    __table_args__ = (
        UniqueConstraint("company_id", "number", name="uq_purchases_company_number"),
        UniqueConstraint("company_id", "id", name="uq_purchases_company_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    number: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)
    received_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class PurchaseItem(Base):
    __tablename__ = "purchase_items"
    __table_args__ = (
        UniqueConstraint("company_id", "purchase_id", "id", name="uq_purchase_items_company_purchase_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    purchase_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    quantity: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    unit_cost: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)


class PurchaseAudit(Base):
    __tablename__ = "purchase_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    purchase_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    before_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PurchaseReceipt(Base):
    __tablename__ = "purchase_receipts"
    __table_args__ = (
        UniqueConstraint("company_id", "id", "purchase_id", name="uq_purchase_receipts_company_id_purchase"),
        UniqueConstraint("company_id", "idempotency_key", name="uq_purchase_receipts_company_idempotency"),
        ForeignKeyConstraint(["company_id", "purchase_id"], ["purchases.company_id", "purchases.id"], name="fk_purchase_receipts_purchase"),
        ForeignKeyConstraint(["company_id", "branch_id", "pos_id"], ["point_of_sales.company_id", "point_of_sales.branch_id", "point_of_sales.id"], name="fk_purchase_receipts_operational_pos"),
        CheckConstraint("(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)", name="ck_purchase_receipts_operational_scope"),
        Index("ix_purchase_receipts_company_purchase", "company_id", "purchase_id"),
        Index("ix_purchase_receipts_company_branch_pos", "company_id", "branch_id", "pos_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    purchase_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), nullable=False)
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    pos_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    received_by: Mapped[str] = mapped_column(String(80), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)


class PurchaseReceiptItem(Base):
    __tablename__ = "purchase_receipt_items"
    __table_args__ = (
        UniqueConstraint("company_id", "receipt_id", "purchase_item_id", name="uq_purchase_receipt_items_line"),
        ForeignKeyConstraint(["company_id", "receipt_id", "purchase_id"], ["purchase_receipts.company_id", "purchase_receipts.id", "purchase_receipts.purchase_id"], name="fk_purchase_receipt_items_receipt"),
        ForeignKeyConstraint(["company_id", "purchase_id", "purchase_item_id"], ["purchase_items.company_id", "purchase_items.purchase_id", "purchase_items.id"], name="fk_purchase_receipt_items_purchase_item"),
        CheckConstraint("quantity > 0", name="ck_purchase_receipt_items_quantity_positive"),
        Index("ix_purchase_receipt_items_company_purchase", "company_id", "purchase_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    receipt_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    purchase_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    purchase_item_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    quantity: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    unit_cost: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)


class CashRegister(Base):
    __tablename__ = "cash_registers"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "branch_id", "pos_id"], ["point_of_sales.company_id", "point_of_sales.branch_id", "point_of_sales.id"], name="fk_cash_registers_operational_pos"),
        CheckConstraint("(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)", name="ck_cash_registers_operational_scope"),
        Index("uq_cash_registers_one_open_per_company_legacy", "company_id", unique=True, sqlite_where=text("status = 'OPEN' AND pos_id IS NULL"), postgresql_where=text("status = 'OPEN' AND pos_id IS NULL")),
        Index("uq_cash_registers_one_open_per_pos", "company_id", "pos_id", unique=True, sqlite_where=text("status = 'OPEN' AND pos_id IS NOT NULL"), postgresql_where=text("status = 'OPEN' AND pos_id IS NOT NULL")),
        Index("ix_cash_registers_company_branch_pos", "company_id", "branch_id", "pos_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    pos_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="OPEN")
    opening_float: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    opened_by: Mapped[str] = mapped_column(String(80), nullable=False)
    closed_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    close_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class CashMovement(Base):
    __tablename__ = "cash_movements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    register_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(12), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class Sale(Base):
    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("company_id", "idempotency_key", name="uq_sales_company_idempotency"),
        ForeignKeyConstraint(["company_id", "branch_id", "pos_id"], ["point_of_sales.company_id", "point_of_sales.branch_id", "point_of_sales.id"], name="fk_sales_operational_pos"),
        CheckConstraint("(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)", name="ck_sales_operational_scope"),
        Index("ix_sales_company_branch_pos_created_at", "company_id", "branch_id", "pos_id", "created_at"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    pos_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    register_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETED")
    operator: Mapped[str] = mapped_column(String(80), nullable=False)
    subtotal: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    discount_total: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    total: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    discount_authorizer: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class SaleItem(Base):
    __tablename__ = "sale_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sale_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(14, 3), nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    discount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False, default=0)
    line_total: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)

class ManualSale(Base):
    __tablename__ = "manual_sales"
    __table_args__ = (
        UniqueConstraint("company_id", "idempotency_key", name="uq_manual_sales_company_idempotency"),
        ForeignKeyConstraint(["company_id", "branch_id", "pos_id"], ["point_of_sales.company_id", "point_of_sales.branch_id", "point_of_sales.id"], name="fk_manual_sales_operational_pos"),
        CheckConstraint("(branch_id IS NULL AND pos_id IS NULL) OR (branch_id IS NOT NULL AND pos_id IS NOT NULL)", name="ck_manual_sales_operational_scope"),
        CheckConstraint("amount > 0", name="ck_manual_sales_amount_positive"),
        Index("ix_manual_sales_company_register_status", "company_id", "register_id", "status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    branch_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pos_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    register_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING_IDENTIFICATION")
    operator: Mapped[str] = mapped_column(String(80), nullable=False)
    identified_items: Mapped[list | None] = mapped_column(JSON, nullable=True)
    reconciliation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reconciled_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class SalePayment(Base):
    __tablename__ = "sale_payments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sale_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(12), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    machine: Mapped[str | None] = mapped_column(String(80), nullable=True)


class AccountsPayable(Base):
    __tablename__ = "accounts_payable"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    supplier_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    supplier_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    document_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="OPEN")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    paid_by: Mapped[str | None] = mapped_column(String(80), nullable=True)



class PermissionGrant(Base):
    __tablename__ = "permission_grants"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"], name="fk_permission_grants_user"),
        ForeignKeyConstraint(["company_id", "granted_by_user_id"], ["users.company_id", "users.id"], name="fk_permission_grants_granted_by"),
        Index("uq_permission_grants_active", "company_id", "user_id", "permission_code", unique=True,
              sqlite_where=text("revoked_at IS NULL"), postgresql_where=text("revoked_at IS NULL")),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    permission_code: Mapped[str] = mapped_column(String(100), nullable=False)
    granted_by_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"], name="fk_auth_sessions_user"),
        Index("ix_auth_sessions_company_user", "company_id", "user_id"),
        Index("ix_auth_sessions_expires_at", "expires_at"),
    )
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    permissions_version: Mapped[int] = mapped_column(Integer, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AuthorizationAudit(Base):
    __tablename__ = "authorization_audit"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "actor_user_id"], ["users.company_id", "users.id"], name="fk_authorization_audit_actor"),
        Index("ix_authorization_audit_company_time", "company_id", "occurred_at"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(80), nullable=False)
    target_id: Mapped[str] = mapped_column(String(100), nullable=False)
    result: Mapped[str] = mapped_column(String(12), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))



class Company(Base):
    __tablename__ = "companies"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (
        UniqueConstraint("company_id", "id", name="uq_branches_company_id"),
        UniqueConstraint("company_id", "code", name="uq_branches_company_code"),
        ForeignKeyConstraint(["company_id"], ["companies.id"], name="fk_branches_company"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PointOfSale(Base):
    __tablename__ = "point_of_sales"
    __table_args__ = (
        UniqueConstraint("company_id", "id", name="uq_point_of_sales_company_id"),
        UniqueConstraint("company_id", "branch_id", "id", name="uq_point_of_sales_company_branch_id"),
        UniqueConstraint("company_id", "branch_id", "code", name="uq_point_of_sales_branch_code"),
        ForeignKeyConstraint(["company_id", "branch_id"], ["branches.company_id", "branches.id"], name="fk_point_of_sales_branch"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class UserBranchAccess(Base):
    __tablename__ = "user_branch_access"
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "user_id"], ["users.company_id", "users.id"], name="fk_user_branch_access_user"),
        ForeignKeyConstraint(["company_id", "branch_id"], ["branches.company_id", "branches.id"], name="fk_user_branch_access_branch"),
        ForeignKeyConstraint(["company_id", "granted_by_user_id"], ["users.company_id", "users.id"], name="fk_user_branch_access_granted_by"),
        ForeignKeyConstraint(["company_id", "revoked_by_user_id"], ["users.company_id", "users.id"], name="fk_user_branch_access_revoked_by"),
        Index("uq_user_branch_access_active", "company_id", "user_id", "branch_id", unique=True,
              sqlite_where=text("revoked_at IS NULL"), postgresql_where=text("revoked_at IS NULL")),
        Index("ix_user_branch_access_company_user", "company_id", "user_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    branch_id: Mapped[int] = mapped_column(Integer, nullable=False)
    granted_by_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
