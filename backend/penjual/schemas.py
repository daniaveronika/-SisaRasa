
from datetime import date as Date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SellerBaseModel(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )


# ==========================================
# PRODUCT
# ==========================================

class ProductCreate(SellerBaseModel):
    name: str = Field(min_length=1, max_length=150)
    category: str = Field(default="Lainnya", max_length=100)
    description: str = Field(default="", max_length=2000)
    price: Decimal = Field(gt=0)
    stock: int = Field(default=0, ge=0)
    image: str = Field(default="", max_length=2000)
    available: bool = True


class ProductUpdate(SellerBaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    category: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)
    price: Optional[Decimal] = Field(default=None, gt=0)
    stock: Optional[int] = Field(default=None, ge=0)
    image: Optional[str] = Field(default=None, max_length=2000)
    available: Optional[bool] = None


# ==========================================
# PRODUCTION
# ==========================================

class ProductionCreate(SellerBaseModel):
    productId: int = Field(gt=0)
    produced: int = Field(ge=0)
    sold: int = Field(ge=0)
    leftover: int = Field(ge=0)
    date: Date = Field(default_factory=Date.today)
    weather: str = Field(default="Cerah", max_length=50)
    holiday: bool = False

    @model_validator(mode="after")
    def validate_quantity(self):
        if self.sold + self.leftover > self.produced:
            raise ValueError(
                "Jumlah terjual dan sisa tidak boleh melebihi produksi."
            )
        return self


# ==========================================
# FLASH SALE
# ==========================================

class FlashSaleCreate(SellerBaseModel):
    productId: int = Field(gt=0)
    stock: int = Field(gt=0)
    discountPrice: Decimal = Field(gt=0)
    startAt: datetime
    endAt: datetime
    bestBefore: Optional[Date] = None
    active: bool = True

    @model_validator(mode="after")
    def validate_period(self):
        if self.endAt <= self.startAt:
            raise ValueError(
                "Waktu berakhir harus setelah waktu mulai."
            )
        return self


class FlashSaleUpdate(SellerBaseModel):
    active: bool


# ==========================================
# PREDICTION
# ==========================================

class PredictionRequest(SellerBaseModel):
    productId: int = Field(gt=0)
    date: Date
    produced: int = Field(default=0, ge=0)
    sold: int = Field(default=0, ge=0)
    weather: str = "Cerah"
    holiday: bool = False

    @model_validator(mode="after")
    def validate_sales(self):
        if self.sold > self.produced:
            raise ValueError(
                "Jumlah terjual tidak boleh melebihi jumlah produksi."
            )
        return self


# ==========================================
# RESPONSE
# ==========================================

class MessageResponse(BaseModel):
    message: str
