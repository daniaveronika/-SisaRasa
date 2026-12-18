from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=100)
    phone: str = Field(default="", max_length=30)


class LoginRequest(BaseModel):
    email: Optional[str] = None
    username: Optional[str] = None
    identifier: Optional[str] = None
    password: str

    @model_validator(mode="after")
    def _ensure_identifier(self) -> "LoginRequest":
        if not self.login_identifier:
            raise ValueError("Email atau username wajib diisi.")
        return self

    @property
    def login_identifier(self) -> str:
        return (self.identifier or self.email or self.username or "").strip()


class ClaimVoucherRequest(BaseModel):
    flash_sale_id: int


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    username: Optional[str] = None
    phone: str
    role: str = "user"
    created_at: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ProductResponse(BaseModel):
    id: int
    tenant_id: int
    tenant_code: str
    tenant_name: str
    tenant_address: str
    tenant_open_hours: str
    name: str
    category: str
    description: str
    price: int
    image_url: str
    is_featured: bool
    flash_sale_id: Optional[int] = None
    discount_price: Optional[int] = None
    flash_sale_stock: Optional[int] = None
    best_before: Optional[str] = None


class FlashSaleResponse(BaseModel):
    id: int
    product_id: int
    tenant_id: int
    tenant_code: str
    tenant_name: str
    tenant_address: str
    tenant_open_hours: str
    name: str
    category: str
    description: str
    image_url: str
    normal_price: int
    discount_price: int
    discount_percent: int
    stock: int
    initial_stock: int
    best_before: str
    expires_at: str
    is_active: bool


class VoucherResponse(BaseModel):
    id: int
    user_id: int
    flash_sale_id: int
    product_id: int
    tenant_id: int
    tenant_code: str
    tenant_name: str
    tenant_address: str
    tenant_open_hours: str
    product_name: str
    product_category: str
    product_description: str
    image_url: str
    normal_price: int
    voucher_code: str
    price_paid: int
    best_before: str
    expires_at: str
    status: str
    claimed_at: str
    used_at: Optional[str] = None


class VoucherOrderResponse(BaseModel):
    transaction_id: int
    transaction_code: str
    flash_sale_id: int
    product_id: int
    tenant_id: int
    product_name: str
    tenant_name: str
    total_amount: int
    payment_method: str
    payment_status: str
    status: str


class SimulatePaymentRequest(BaseModel):
    outcome: Literal["paid", "failed"]
    payment_method: Literal["online", "qris", "cash", "other"] = "online"


class PaymentResultResponse(BaseModel):
    transaction_id: int
    transaction_code: str
    payment_status: str
    status: str
    payment_method: Optional[str] = None
    paid_at: Optional[str] = None
    voucher: Optional[VoucherResponse] = None

