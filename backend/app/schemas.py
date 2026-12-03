from datetime import datetime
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
