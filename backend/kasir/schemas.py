from typing import Literal, Optional, List
from pydantic import AliasChoices, BaseModel, Field, field_validator

from backend.pengguna.schemas import VoucherResponse


class ItemTransaksi(BaseModel):
    id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class CheckoutRequest(BaseModel):
    items: List[ItemTransaksi] = Field(min_length=1)
    payment: Literal["cash", "qris"]
    voucher: Optional[str] = None


class ValidasiVoucher(BaseModel):
    code: str = Field(min_length=1, max_length=100)


class CashierRedeemVoucherRequest(BaseModel):
    voucher_code: str = Field(
        ...,
        validation_alias=AliasChoices("voucher_code", "code"),
        min_length=1,
        max_length=100,
    )

    @field_validator("voucher_code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Kode voucher tidak boleh kosong.")
        return cleaned


class CashierRedeemVoucherResponse(VoucherResponse):
    redeemed_by: Optional[int] = None
    redeemed_at: Optional[str] = None
    user_name: str = ""
    user_email: str = ""
    user_phone: str = ""
