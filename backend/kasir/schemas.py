from typing import Literal, Optional, List
from pydantic import BaseModel, Field


class ItemTransaksi(BaseModel):
    id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class CheckoutRequest(BaseModel):
    items: List[ItemTransaksi] = Field(min_length=1)
    payment: Literal["cash", "qris"]
    voucher: Optional[str] = None


class ValidasiVoucher(BaseModel):
    code: str = Field(min_length=1, max_length=100)
