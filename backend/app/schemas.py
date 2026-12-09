from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class LoginRequest(BaseModel):
    company_id: str = Field(min_length=1, max_length=64)
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)

class TokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int

class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=80)
    barcode: str | None = Field(default=None, max_length=32)
    description: str = Field(min_length=1, max_length=240)
    brand: str | None = Field(default=None, max_length=120)
    manufacturer_code: str | None = Field(default=None, max_length=100)
    oem_code: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    subcategory: str | None = Field(default=None, max_length=100)
    unit: str = Field(default="UN", min_length=1, max_length=12)
    sale_price: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)

class ProductCsvImportRequest(BaseModel):
    csv_content: str = Field(min_length=1, max_length=2_000_000)


class ProductRead(ProductCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company_id: str
    active: bool
    created_at: datetime

class VehicleApplicationCreate(BaseModel):
    vehicle_make: str = Field(min_length=1, max_length=80)
    vehicle_model: str = Field(min_length=1, max_length=100)
    year_start: int | None = Field(default=None, ge=1900, le=2200)
    year_end: int | None = Field(default=None, ge=1900, le=2200)
    engine: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_year_range(self):
        if self.year_start and self.year_end and self.year_end < self.year_start:
            raise ValueError("Ano final não pode ser anterior ao ano inicial.")
        return self

class VehicleApplicationRead(VehicleApplicationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int

class InventoryMovementCreate(BaseModel):
    direction: Literal["IN", "OUT"]
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=4)
    reference: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=500)

class InventoryMovementRead(InventoryMovementCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    branch_id: int | None
    pos_id: int | None
    created_by: str
    created_at: datetime

class ProductStockRead(BaseModel):
    product_id: int
    sku: str
    description: str
    unit: str
    quantity: Decimal

class SupplierCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    document: str | None = Field(default=None, max_length=24)
    phone: str | None = Field(default=None, max_length=30)

class SupplierRead(SupplierCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    active: bool

class PurchaseItemCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    unit_cost: Decimal = Field(ge=0, max_digits=14, decimal_places=4)

class PurchaseCreate(BaseModel):
    supplier_id: int = Field(gt=0)
    number: str = Field(min_length=1, max_length=40)
    notes: str | None = Field(default=None, max_length=500)
    items: list[PurchaseItemCreate] = Field(min_length=1, max_length=500)

class PurchaseItemRead(PurchaseItemCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    received_quantity: Decimal = Decimal("0.000")
    remaining_quantity: Decimal = Decimal("0.000")


class PurchaseReceiveItemCreate(BaseModel):
    purchase_item_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class PurchaseReceiveCreate(BaseModel):
    items: list[PurchaseReceiveItemCreate] | None = Field(default=None, min_length=1, max_length=500)
    notes: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=80)


class PurchaseReceiptItemRead(BaseModel):
    purchase_item_id: int
    product_id: int
    sku: str
    description: str
    quantity: Decimal
    unit_cost: Decimal


class PurchaseReceiptRead(BaseModel):
    id: int
    idempotency_key: str
    branch_id: int | None
    branch_name: str | None
    pos_id: int | None
    received_by: str
    received_at: datetime
    notes: str | None
    items: list[PurchaseReceiptItemRead]


class PurchaseRead(BaseModel):
    id: int
    supplier_id: int
    number: str
    status: str
    notes: str | None
    created_by: str
    received_by: str | None
    created_at: datetime
    received_at: datetime | None
    items: list[PurchaseItemRead]
    receipts: list[PurchaseReceiptRead] = Field(default_factory=list)


class PurchaseUpdate(PurchaseCreate):
    pass


class CashRegisterOpen(BaseModel):
    opening_float: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class CashRegisterClose(BaseModel):
    reason: str | None = Field(default=None, max_length=500)

class CashMovementCreate(BaseModel):
    movement_type: Literal["SANGRIA", "SUPRIMENTO"]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    notes: str | None = Field(default=None, max_length=300)

class SaleItemCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    discount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)

class SalePaymentCreate(BaseModel):
    method: Literal["DINHEIRO", "PIX", "CARTAO"]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    machine: str | None = Field(default=None, max_length=80)

class SaleCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=80)
    register_id: int | None = Field(default=None, gt=0)
    items: list[SaleItemCreate] = Field(min_length=1, max_length=200)
    payments: list[SalePaymentCreate] = Field(min_length=1, max_length=10)
    discount_authorizer_username: str | None = Field(default=None, max_length=80)
    discount_authorizer_password: str | None = Field(default=None, max_length=256)


class DiscountLimitUpdate(BaseModel):
    discount_limit_pct: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)


class ManualSaleCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=80)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class ManualSaleItemIdentify(BaseModel):
    product_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class ManualSaleReconcile(BaseModel):
    items: list[ManualSaleItemIdentify] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=3, max_length=500)
    owner_username: str | None = Field(default=None, max_length=80)
    owner_password: str | None = Field(default=None, max_length=256)
