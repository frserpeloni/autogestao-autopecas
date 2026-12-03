from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=80)
    barcode: str | None = Field(default=None, max_length=32)
    description: str = Field(min_length=1, max_length=240)
    brand: str | None = Field(default=None, max_length=120)
    manufacturer_code: str | None = Field(default=None, max_length=100)
    oem_code: str | None = Field(default=None, max_length=100)
    unit: str = Field(default="UN", min_length=1, max_length=12)


class ProductRead(ProductCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company_id: str
    active: bool
    created_at: datetime
