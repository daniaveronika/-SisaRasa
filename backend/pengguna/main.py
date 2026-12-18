from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
import secrets
import os
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from backend.database import get_connection
from backend.kasir.router import router as kasir_router
from backend.penjual.router import router as penjual_router
from backend.auth import (
    get_current_user,
    register_user,
    login_user,
    create_access_token,saya 
)
from backend.voucher_utils import (
    WIB_TIMEZONE,
    _USER_VOUCHER_FROM_SQL,
    _USER_VOUCHER_SELECT_SQL,
    _VOUCHER_STATUS_FROM_INPUT,
    _VOUCHER_STATUS_MAP,
    _calculate_voucher_expires_at,
    _format_date_iso,
    _format_datetime_iso,
    _generate_unique_voucher_code,
    _map_voucher_status,
    _row_to_voucher,
    _sync_expired_vouchers,
)
from .schemas import (
    AuthResponse,
    ClaimVoucherRequest,
    FlashSaleResponse,
    LoginRequest,
    PaymentResultResponse,
    ProductResponse,
    RegisterRequest,
    SimulatePaymentRequest,
    UserResponse,
    VoucherOrderResponse,
    VoucherResponse,
)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield

app = FastAPI(
    title="SisaRasa Analytics â€” Customer API",
    description="API Konsumen untuk redistribusi makanan berlebih UMKM katering via flash sale & voucher digital.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:5173"
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _row_to_product(row) -> ProductResponse:
    best_before = row["best_before"]
    if best_before is not None:
        best_before = (
            best_before.date().isoformat()
            if isinstance(best_before, datetime)
            else best_before.isoformat()
            if hasattr(best_before, "isoformat")
            else str(best_before)
        )

    return ProductResponse(
        id=row["id"],
        tenant_id=row["tenant_id"],
        tenant_code=row["tenant_code"] or "",
        tenant_name=row["tenant_name"] or "",
        tenant_address=row["tenant_address"] or "",
        tenant_open_hours=row["tenant_open_hours"] or "",
        name=row["name"] or "",
        category=row["category"] or "",
        description=row["description"] or "",
        price=int(row["price"]),
        image_url=row["image_url"] or "",
        is_featured=bool(row["is_featured"]),
        flash_sale_id=row["flash_sale_id"],
        discount_price=(
            int(row["discount_price"])
            if row["discount_price"] is not None
            else None
        ),
        flash_sale_stock=row["flash_sale_stock"],
        best_before=best_before,
    )


def _row_to_flash_sale(row) -> FlashSaleResponse:
    normal_p = int(row["normal_price"])
    disc_p = int(row["discount_price"])
    disc_pct = round(((normal_p - disc_p) / normal_p) * 100) if normal_p > 0 else 0

    best_before = row["best_before"]
    if best_before is None:
        best_before_str = ""
    elif isinstance(best_before, datetime):
        best_before_str = best_before.date().isoformat()
    elif hasattr(best_before, "isoformat"):
        best_before_str = best_before.isoformat()
    else:
        best_before_str = str(best_before)

    expires_at = row["expires_at"]
    if expires_at is None:
        expires_at_str = ""
    elif hasattr(expires_at, "isoformat"):
        expires_at_str = expires_at.isoformat()
    else:
        expires_at_str = str(expires_at)

    return FlashSaleResponse(
        id=int(row["id"]),
        product_id=int(row["product_id"]),
        tenant_id=int(row["tenant_id"]),
        tenant_code=row["tenant_code"] or "",
        tenant_name=row["tenant_name"] or "",
        tenant_address=row["tenant_address"] or "",
        tenant_open_hours=row["tenant_open_hours"] or "",
        name=row["name"] or "",
        category=row["category"] or "",
        description=row["description"] or "",
        image_url=row["image_url"] or "",
        normal_price=normal_p,
        discount_price=disc_p,
        discount_percent=disc_pct,
        stock=int(row["stock"]),
        initial_stock=int(row["initial_stock"]),
        best_before=best_before_str,
        expires_at=expires_at_str,
        is_active=bool(row["is_active"]),
    )


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "sisarasa-customer-api"}



def _build_user_response(user_data: dict, default_role: str = "user") -> UserResponse:
    created_at = user_data["created_at"]
    return UserResponse(
        id=user_data["id"],
        name=user_data["name"],
        email=user_data.get("email") or "",
        username=user_data.get("username"),
        phone=user_data.get("phone") or "",
        role=user_data.get("role") or default_role,
        created_at=(
            created_at.isoformat()
            if hasattr(created_at, "isoformat")
            else str(created_at)
        ),
    )


@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest):
    user_data = register_user(
        name=payload.name,
        email=payload.email,
        password=payload.password,
        phone=payload.phone
    )

    user = _build_user_response(user_data, default_role="user")
    token = create_access_token(user.id, user.email)

    return AuthResponse(
        access_token=token,
        user=user
    )

@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest):
    result = login_user(
        identifier=payload.login_identifier,
        password=payload.password
    )

    user = _build_user_response(result["user"])

    return AuthResponse(
        access_token=result["access_token"],
        user=user
    )

@app.get("/api/auth/me", response_model=UserResponse)
def get_me(current_user: dict = Depends(get_current_user)):
    return _build_user_response(current_user)

_PRODUCT_SELECT_SQL = """
    p.id,
    p.tenant_id,
    t.code AS tenant_code,
    t.name AS tenant_name,
    t.address AS tenant_address,
    t.open_hours AS tenant_open_hours,
    p.name,
    p.category,
    p.description,
    p.price,
    p.image_url,
    p.is_featured,
    fs.id AS flash_sale_id,
    fs.discount_price,
    fs.remaining_stock AS flash_sale_stock,
    fs.best_before
"""

_PRODUCT_FROM_SQL = """
    FROM products p
    JOIN tenants t ON t.id = p.tenant_id
    LEFT JOIN LATERAL (
        SELECT
            fs.id,
            fs.discount_price,
            fs.remaining_stock,
            fs.best_before
        FROM flash_sales fs
        WHERE fs.product_id = p.id
          AND fs.is_active = TRUE
          AND fs.starts_at <= NOW()
          AND fs.ends_at >= NOW()
          AND fs.remaining_stock > 0
          AND (fs.best_before IS NULL OR fs.best_before >= CURRENT_DATE)
        ORDER BY fs.ends_at ASC, fs.discount_price ASC, fs.id ASC
        LIMIT 1
    ) fs ON TRUE
"""


@app.get("/api/products")
def list_products(
    category: Optional[str] = Query(default=None, description="Comma-separated categories: Makanan,Minuman,Jajanan"),
    sort_by: str = Query(default="default", description="default, name_asc, name_desc, price_asc, price_desc"),
    search: Optional[str] = Query(default=None),
    featured: Optional[bool] = Query(default=None),
    limit: Optional[int] = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    where_clauses = []
    params: list = []

    if category:
        cats = [c.strip() for c in category.split(",") if c.strip()]
        if cats:
            placeholders = ",".join("%s" for _ in cats)
            where_clauses.append(f"p.category IN ({placeholders})")
            params.extend(cats)

    if search and search.strip():
        like_q = f"%{search.strip()}%"
        where_clauses.append("(p.name ILIKE %s OR p.description ILIKE %s OR t.name ILIKE %s)")
        params.extend([like_q, like_q, like_q])

    if featured is not None:
        where_clauses.append("p.is_featured = %s")
        params.append(featured)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    order_map = {
        "default": "p.is_featured DESC, p.id ASC",
        "name_asc": "p.name ASC",
        "name_desc": "p.name DESC",
        "price_asc": "p.price ASC, p.name ASC",
        "price_desc": "p.price DESC, p.name ASC",
    }
    order_sql = order_map.get(sort_by, order_map["default"])

    base_select = f"""
        {_PRODUCT_FROM_SQL}
        {where_sql}
    """

    query = f"""
        SELECT
            {_PRODUCT_SELECT_SQL}
        {base_select}
        ORDER BY {order_sql}
    """
    exec_params = list(params)
    if limit is not None:
        query += " LIMIT %s OFFSET %s"
        exec_params.extend([limit, offset])

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS total {base_select}",
            params or None,
        ).fetchone()["total"]
        rows = conn.execute(query, exec_params or None).fetchall()

    return {
        "items": [_row_to_product(r) for r in rows],
        "total": total,
    }


@app.get("/api/products/{product_id}", response_model=ProductResponse)
def get_product_detail(product_id: int):
    with get_connection() as conn:
        row = conn.execute(
            f"""
            SELECT
                {_PRODUCT_SELECT_SQL}
            {_PRODUCT_FROM_SQL}
            WHERE p.id = %s
            """,
            (product_id,),
        ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Produk tidak ditemukan.")
    return _row_to_product(row)


_FLASH_SALE_SELECT_SQL = """
    fs.id,
    fs.product_id,
    fs.tenant_id,
    t.code AS tenant_code,
    t.name AS tenant_name,
    t.address AS tenant_address,
    t.open_hours AS tenant_open_hours,
    p.name,
    p.category,
    p.description,
    p.image_url,
    p.price AS normal_price,
    fs.discount_price,
    fs.remaining_stock AS stock,
    fs.initial_stock,
    fs.best_before,
    fs.ends_at AS expires_at,
    fs.is_active
"""

_FLASH_SALE_FROM_SQL = """
    FROM flash_sales fs
    JOIN products p ON p.id = fs.product_id AND p.tenant_id = fs.tenant_id
    JOIN tenants t ON t.id = fs.tenant_id
"""


@app.get("/api/flash-sales")
def list_flash_sales(
    category: Optional[str] = Query(default=None),
    sort_by: str = Query(default="default", description="default, name_asc, name_desc, price_asc, price_desc, stock_desc"),
    search: Optional[str] = Query(default=None),
    limit: Optional[int] = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    where_clauses = [
        "fs.is_active = TRUE",
        "fs.starts_at <= NOW()",
        "fs.ends_at >= NOW()",
        "fs.remaining_stock > 0",
        "p.is_available = TRUE",
        "fs.tenant_id = p.tenant_id",
        "(fs.best_before IS NULL OR fs.best_before >= CURRENT_DATE)",
    ]
    params: list = []

    if category:
        cats = [c.strip() for c in category.split(",") if c.strip()]
        if cats:
            placeholders = ",".join("%s" for _ in cats)
            where_clauses.append(f"p.category IN ({placeholders})")
            params.extend(cats)

    if search and search.strip():
        like_q = f"%{search.strip()}%"
        where_clauses.append("(p.name ILIKE %s OR p.description ILIKE %s OR t.name ILIKE %s)")
        params.extend([like_q, like_q, like_q])

    where_sql = "WHERE " + " AND ".join(where_clauses)

    order_map = {
        "default": "fs.id ASC",
        "name_asc": "p.name ASC",
        "name_desc": "p.name DESC",
        "price_asc": "fs.discount_price ASC, p.name ASC",
        "price_desc": "fs.discount_price DESC, p.name ASC",
        "stock_desc": "fs.remaining_stock DESC, p.name ASC",
    }
    order_sql = order_map.get(sort_by, order_map["default"])

    base_select = f"""
        {_FLASH_SALE_FROM_SQL}
        {where_sql}
    """

    query = f"""
        SELECT
            {_FLASH_SALE_SELECT_SQL}
        {base_select}
        ORDER BY {order_sql}
    """
    exec_params = list(params)
    if limit is not None:
        query += " LIMIT %s OFFSET %s"
        exec_params.extend([limit, offset])

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS total {base_select}",
            params or None,
        ).fetchone()["total"]
        rows = conn.execute(query, exec_params or None).fetchall()

    return {
        "items": [_row_to_flash_sale(r) for r in rows],
        "total": total,
    }


@app.get("/api/flash-sales/{flash_sale_id}", response_model=FlashSaleResponse)
def get_flash_sale_detail(flash_sale_id: int):
    with get_connection() as conn:
        row = conn.execute(
            f"""
            SELECT
                {_FLASH_SALE_SELECT_SQL}
            {_FLASH_SALE_FROM_SQL}
            WHERE fs.id = %s
            """,
            (flash_sale_id,),
        ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Produk flash sale tidak ditemukan.")
    return _row_to_flash_sale(row)


def _generate_unique_transaction_code(conn) -> str:
    """Generate a unique TX-SR-YYYYMMDD-XXXXXXXX transaction code."""
    date_part = datetime.now(WIB_TIMEZONE).strftime("%Y%m%d")
    for _ in range(20):
        code = f"TX-SR-{date_part}-{secrets.token_hex(4).upper()}"
        exists = conn.execute(
            "SELECT 1 FROM transactions WHERE transaction_code = %s",
            (code,),
        ).fetchone()
        if not exists:
            return code
    return f"TX-SR-{date_part}-{secrets.token_hex(6).upper()}"


def _get_flash_sale_purchase_error(
    fs_row: Optional[dict],
    quantity: int = 1,
) -> Optional[tuple[int, str]]:
    """Validate flash sale and product eligibility for voucher purchase."""
    if not fs_row or not fs_row["is_active"]:
        return (status.HTTP_404_NOT_FOUND, "Penawaran flash sale tidak tersedia.")
    if not fs_row["is_available"]:
        return (status.HTTP_409_CONFLICT, "Produk flash sale sedang tidak tersedia.")
    if not fs_row["is_started"]:
        return (status.HTTP_400_BAD_REQUEST, "Penawaran flash sale belum dimulai.")
    if not fs_row["is_not_ended"] or not fs_row["is_before_best_before"]:
        return (status.HTTP_400_BAD_REQUEST, "Penawaran flash sale ini telah berakhir.")
    if int(fs_row["product_stock"]) < quantity:
        return (status.HTTP_409_CONFLICT, "Maaf, stok produk ini sudah habis.")
    if int(fs_row["remaining_stock"]) < quantity:
        return (status.HTTP_409_CONFLICT, "Maaf, stok flash sale untuk produk ini sudah habis.")
    return None


@app.post(
    "/api/vouchers/claim",
    response_model=VoucherOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def claim_voucher(
    payload: ClaimVoucherRequest,
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    with get_connection() as conn:
        _sync_expired_vouchers(conn)
        with conn.transaction():
            fs = conn.execute(
                """
                SELECT
                    fs.id AS flash_sale_id,
                    fs.product_id,
                    fs.tenant_id,
                    fs.discount_price,
                    fs.remaining_stock,
                    fs.is_active,
                    p.name AS product_name,
                    p.stock AS product_stock,
                    p.is_available,
                    t.name AS tenant_name,
                    (fs.starts_at <= NOW()) AS is_started,
                    (fs.ends_at >= NOW()) AS is_not_ended,
                    (fs.best_before IS NULL OR fs.best_before >= CURRENT_DATE) AS is_before_best_before
                FROM flash_sales fs
                JOIN products p
                  ON p.id = fs.product_id
                 AND p.tenant_id = fs.tenant_id
                JOIN tenants t
                  ON t.id = fs.tenant_id
                WHERE fs.id = %s
                """,
                (payload.flash_sale_id,),
            ).fetchone()

            err = _get_flash_sale_purchase_error(fs, quantity=1)
            if err:
                raise HTTPException(status_code=err[0], detail=err[1])

            existing_active = conn.execute(
                """
                SELECT id
                FROM user_vouchers
                WHERE user_id = %s
                  AND flash_sale_id = %s
                  AND status = 'active'
                LIMIT 1
                """,
                (current_user["id"], payload.flash_sale_id),
            ).fetchone()
            if existing_active:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Anda sudah memiliki voucher aktif untuk produk flash sale ini. Silakan cek halaman Voucher.",
                )

            existing_pending = conn.execute(
                """
                SELECT
                    tx.id AS transaction_id,
                    tx.transaction_code,
                    tx.total_amount,
                    tx.payment_method,
                    tx.payment_status,
                    tx.status,
                    ti.flash_sale_id,
                    ti.product_id,
                    ti.tenant_id,
                    ti.product_name,
                    t.name AS tenant_name
                FROM transactions tx
                JOIN transaction_items ti ON ti.transaction_id = tx.id
                JOIN tenants t ON t.id = ti.tenant_id
                WHERE tx.user_id = %s
                  AND tx.transaction_type = 'voucher_purchase'
                  AND tx.payment_status = 'pending'
                  AND tx.status = 'pending'
                  AND ti.flash_sale_id = %s
                ORDER BY tx.created_at DESC, tx.id DESC
                LIMIT 1
                """,
                (current_user["id"], payload.flash_sale_id),
            ).fetchone()
            if existing_pending:
                response.status_code = status.HTTP_200_OK
                return VoucherOrderResponse(
                    transaction_id=int(existing_pending["transaction_id"]),
                    transaction_code=existing_pending["transaction_code"],
                    flash_sale_id=int(existing_pending["flash_sale_id"]),
                    product_id=int(existing_pending["product_id"]),
                    tenant_id=int(existing_pending["tenant_id"]),
                    product_name=existing_pending["product_name"],
                    tenant_name=existing_pending["tenant_name"],
                    total_amount=int(existing_pending["total_amount"]),
                    payment_method=existing_pending["payment_method"] or "online",
                    payment_status=existing_pending["payment_status"],
                    status=existing_pending["status"],
                )

            tx_code = _generate_unique_transaction_code(conn)
            tx_price = fs["discount_price"]

            tx_row = conn.execute(
                """
                INSERT INTO transactions (
                    transaction_code,
                    user_id,
                    cashier_id,
                    transaction_type,
                    total_amount,
                    payment_method,
                    payment_status,
                    status,
                    paid_at
                )
                VALUES (%s, %s, NULL, 'voucher_purchase', %s, 'online', 'pending', 'pending', NULL)
                RETURNING id, transaction_code, total_amount, payment_method, payment_status, status
                """,
                (tx_code, current_user["id"], tx_price),
            ).fetchone()

            conn.execute(
                """
                INSERT INTO transaction_items (
                    transaction_id,
                    product_id,
                    tenant_id,
                    flash_sale_id,
                    product_name,
                    quantity,
                    unit_price,
                    subtotal
                )
                VALUES (%s, %s, %s, %s, %s, 1, %s, %s)
                """,
                (
                    tx_row["id"],
                    fs["product_id"],
                    fs["tenant_id"],
                    fs["flash_sale_id"],
                    fs["product_name"],
                    tx_price,
                    tx_price,
                ),
            )

    response.status_code = status.HTTP_201_CREATED
    return VoucherOrderResponse(
        transaction_id=int(tx_row["id"]),
        transaction_code=tx_row["transaction_code"],
        flash_sale_id=int(fs["flash_sale_id"]),
        product_id=int(fs["product_id"]),
        tenant_id=int(fs["tenant_id"]),
        product_name=fs["product_name"],
        tenant_name=fs["tenant_name"],
        total_amount=int(tx_row["total_amount"]),
        payment_method=tx_row["payment_method"] or "online",
        payment_status=tx_row["payment_status"],
        status=tx_row["status"],
    )


@app.post(
    "/api/vouchers/transactions/{transaction_id}/pay",
    response_model=PaymentResultResponse,
)
def pay_voucher_transaction(
    transaction_id: int,
    payload: SimulatePaymentRequest,
    current_user: dict = Depends(get_current_user),
):
    failure_detail: Optional[str] = None
    result: Optional[PaymentResultResponse] = None

    with get_connection() as conn:
        _sync_expired_vouchers(conn)
        with conn.transaction():
            tx = conn.execute(
                """
                SELECT
                    id,
                    transaction_code,
                    user_id,
                    total_amount,
                    payment_method,
                    payment_status,
                    status,
                    paid_at
                FROM transactions
                WHERE id = %s
                  AND user_id = %s
                  AND transaction_type = 'voucher_purchase'
                FOR UPDATE
                """,
                (transaction_id, current_user["id"]),
            ).fetchone()

            if not tx:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Transaksi voucher tidak ditemukan.",
                )

            if tx["payment_status"] == "paid" and tx["status"] == "completed":
                existing_voucher = conn.execute(
                    f"""
                    SELECT
                        {_USER_VOUCHER_SELECT_SQL}
                    {_USER_VOUCHER_FROM_SQL}
                    WHERE uv.purchase_transaction_id = %s
                      AND uv.user_id = %s
                    LIMIT 1
                    """,
                    (transaction_id, current_user["id"]),
                ).fetchone()
                return PaymentResultResponse(
                    transaction_id=int(tx["id"]),
                    transaction_code=tx["transaction_code"],
                    payment_status=tx["payment_status"],
                    status=tx["status"],
                    payment_method=tx["payment_method"],
                    paid_at=_format_datetime_iso(tx["paid_at"]) if tx["paid_at"] is not None else None,
                    voucher=_row_to_voucher(existing_voucher) if existing_voucher else None,
                )

            if tx["payment_status"] == "failed" or tx["status"] == "cancelled":
                if payload.outcome == "failed":
                    return PaymentResultResponse(
                        transaction_id=int(tx["id"]),
                        transaction_code=tx["transaction_code"],
                        payment_status=tx["payment_status"],
                        status=tx["status"],
                        payment_method=tx["payment_method"],
                        paid_at=None,
                        voucher=None,
                    )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Transaksi pembayaran ini sudah gagal/dibatalkan dan tidak dapat dibayar ulang.",
                )

            if tx["payment_status"] != "pending" or tx["status"] != "pending":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Status transaksi tidak valid untuk diproses.",
                )

            items = conn.execute(
                """
                SELECT
                    id,
                    product_id,
                    tenant_id,
                    flash_sale_id,
                    product_name,
                    quantity,
                    unit_price,
                    subtotal
                FROM transaction_items
                WHERE transaction_id = %s
                ORDER BY id ASC
                """,
                (transaction_id,),
            ).fetchall()

            if len(items) != 1 or items[0]["flash_sale_id"] is None:
                conn.execute(
                    """
                    UPDATE transactions
                    SET payment_status = 'failed',
                        status = 'cancelled',
                        payment_method = %s
                    WHERE id = %s AND payment_status = 'pending'
                    """,
                    (payload.payment_method, transaction_id),
                )
                failure_detail = "Detail item transaksi flash sale tidak valid."
            elif payload.outcome == "failed":
                failed_tx = conn.execute(
                    """
                    UPDATE transactions
                    SET payment_status = 'failed',
                        status = 'cancelled',
                        payment_method = %s
                    WHERE id = %s AND payment_status = 'pending'
                    RETURNING id, transaction_code, payment_status, status, payment_method, paid_at
                    """,
                    (payload.payment_method, transaction_id),
                ).fetchone()
                result = PaymentResultResponse(
                    transaction_id=int(failed_tx["id"]),
                    transaction_code=failed_tx["transaction_code"],
                    payment_status=failed_tx["payment_status"],
                    status=failed_tx["status"],
                    payment_method=failed_tx["payment_method"],
                    paid_at=None,
                    voucher=None,
                )
            else:
                item = items[0]
                qty = int(item["quantity"])
                locked = conn.execute(
                    """
                    SELECT
                        p.id AS product_id,
                        p.tenant_id,
                        p.stock AS product_stock,
                        p.is_available,
                        p.price AS normal_price,
                        p.category AS product_category,
                        p.description AS product_description,
                        p.image_url,
                        t.code AS tenant_code,
                        t.name AS tenant_name,
                        t.address AS tenant_address,
                        t.open_hours AS tenant_open_hours,
                        fs.id AS flash_sale_id,
                        fs.remaining_stock,
                        fs.is_active,
                        fs.best_before,
                        fs.ends_at,
                        (fs.starts_at <= NOW()) AS is_started,
                        (fs.ends_at >= NOW()) AS is_not_ended,
                        (fs.best_before IS NULL OR fs.best_before >= CURRENT_DATE) AS is_before_best_before
                    FROM products p
                    JOIN flash_sales fs
                      ON fs.product_id = p.id
                     AND fs.tenant_id = p.tenant_id
                    JOIN tenants t
                      ON t.id = p.tenant_id
                    WHERE fs.id = %s
                      AND p.id = %s
                      AND p.tenant_id = %s
                    FOR UPDATE OF p, fs
                    """,
                    (item["flash_sale_id"], item["product_id"], item["tenant_id"]),
                ).fetchone()

                err = _get_flash_sale_purchase_error(locked, quantity=qty)
                if not err:
                    existing_active = conn.execute(
                        """
                        SELECT id
                        FROM user_vouchers
                        WHERE user_id = %s
                          AND flash_sale_id = %s
                          AND status = 'active'
                        LIMIT 1
                        """,
                        (current_user["id"], item["flash_sale_id"]),
                    ).fetchone()
                    if existing_active:
                        err = (
                            status.HTTP_409_CONFLICT,
                            "Anda sudah memiliki voucher aktif untuk produk flash sale ini. Silakan cek halaman Voucher.",
                        )

                if err:
                    conn.execute(
                        """
                        UPDATE transactions
                        SET payment_status = 'failed',
                            status = 'cancelled',
                            payment_method = %s
                        WHERE id = %s AND payment_status = 'pending'
                        """,
                        (payload.payment_method, transaction_id),
                    )
                    failure_detail = err[1]
                else:
                    existing_for_tx = conn.execute(
                        f"""
                        SELECT
                            {_USER_VOUCHER_SELECT_SQL}
                        {_USER_VOUCHER_FROM_SQL}
                        WHERE uv.purchase_transaction_id = %s
                        LIMIT 1
                        """,
                        (transaction_id,),
                    ).fetchone()
                    if existing_for_tx:
                        paid_tx = conn.execute(
                            """
                            UPDATE transactions
                            SET payment_status = 'paid',
                                status = 'completed',
                                payment_method = %s,
                                paid_at = COALESCE(paid_at, NOW())
                            WHERE id = %s
                            RETURNING id, transaction_code, payment_status, status, payment_method, paid_at
                            """,
                            (payload.payment_method, transaction_id),
                        ).fetchone()
                        result = PaymentResultResponse(
                            transaction_id=int(paid_tx["id"]),
                            transaction_code=paid_tx["transaction_code"],
                            payment_status=paid_tx["payment_status"],
                            status=paid_tx["status"],
                            payment_method=paid_tx["payment_method"],
                            paid_at=_format_datetime_iso(paid_tx["paid_at"]) if paid_tx["paid_at"] else None,
                            voucher=_row_to_voucher(existing_for_tx),
                        )
                    else:
                        prod_cur = conn.execute(
                            """
                            UPDATE products
                            SET stock = stock - %s,
                                updated_at = NOW()
                            WHERE id = %s AND tenant_id = %s AND stock >= %s
                            """,
                            (qty, item["product_id"], item["tenant_id"], qty),
                        )
                        if prod_cur.rowcount != 1:
                            raise RuntimeError("Gagal memperbarui stok produk.")

                        fs_cur = conn.execute(
                            """
                            UPDATE flash_sales
                            SET remaining_stock = remaining_stock - %s,
                                updated_at = NOW()
                            WHERE id = %s AND product_id = %s AND tenant_id = %s AND remaining_stock >= %s
                            """,
                            (qty, item["flash_sale_id"], item["product_id"], item["tenant_id"], qty),
                        )
                        if fs_cur.rowcount != 1:
                            raise RuntimeError("Gagal memperbarui stok flash sale.")

                        paid_tx = conn.execute(
                            """
                            UPDATE transactions
                            SET payment_status = 'paid',
                                status = 'completed',
                                payment_method = %s,
                                paid_at = NOW()
                            WHERE id = %s AND payment_status = 'pending'
                            RETURNING id, transaction_code, payment_status, status, payment_method, paid_at
                            """,
                            (payload.payment_method, transaction_id),
                        ).fetchone()

                        voucher_code = _generate_unique_voucher_code(conn, locked["tenant_code"])
                        expires_at = _calculate_voucher_expires_at(
                            locked["best_before"],
                            locked["ends_at"],
                        )
                        uv_row = conn.execute(
                            """
                            INSERT INTO user_vouchers (
                                voucher_code,
                                user_id,
                                flash_sale_id,
                                product_id,
                                tenant_id,
                                purchase_transaction_id,
                                price_paid,
                                status,
                                claimed_at,
                                expires_at,
                                redeemed_at,
                                redeemed_by
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, 'active', NOW(), %s, NULL, NULL)
                            RETURNING
                                id,
                                user_id,
                                flash_sale_id,
                                product_id,
                                tenant_id,
                                voucher_code,
                                price_paid,
                                expires_at,
                                status,
                                claimed_at,
                                redeemed_at AS used_at
                            """,
                            (
                                voucher_code,
                                current_user["id"],
                                item["flash_sale_id"],
                                item["product_id"],
                                item["tenant_id"],
                                transaction_id,
                                item["unit_price"],
                                expires_at,
                            ),
                        ).fetchone()

                        voucher_payload = {
                            **uv_row,
                            "tenant_code": locked["tenant_code"],
                            "tenant_name": locked["tenant_name"],
                            "tenant_address": locked["tenant_address"],
                            "tenant_open_hours": locked["tenant_open_hours"],
                            "product_name": item["product_name"],
                            "product_category": locked["product_category"],
                            "product_description": locked["product_description"],
                            "image_url": locked["image_url"],
                            "normal_price": locked["normal_price"],
                            "best_before": locked["best_before"],
                        }

                        result = PaymentResultResponse(
                            transaction_id=int(paid_tx["id"]),
                            transaction_code=paid_tx["transaction_code"],
                            payment_status=paid_tx["payment_status"],
                            status=paid_tx["status"],
                            payment_method=paid_tx["payment_method"],
                            paid_at=_format_datetime_iso(paid_tx["paid_at"]) if paid_tx["paid_at"] else None,
                            voucher=_row_to_voucher(voucher_payload),
                        )

    if failure_detail is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=failure_detail,
        )

    return result


@app.get("/api/vouchers")
def list_user_vouchers(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    current_user: dict = Depends(get_current_user),
):
    where_clauses = ["uv.user_id = %s"]
    params: list = [current_user["id"]]

    if status_filter and status_filter.strip().lower() not in ("all", "semua"):
        normalized_status = status_filter.strip().lower()
        db_status = _VOUCHER_STATUS_FROM_INPUT.get(normalized_status, normalized_status)
        where_clauses.append("uv.status = %s")
        params.append(db_status)

    if search and search.strip():
        like_q = f"%{search.strip()}%"
        where_clauses.append(
            "(p.name ILIKE %s OR t.name ILIKE %s OR uv.voucher_code ILIKE %s)"
        )
        params.extend([like_q, like_q, like_q])

    where_sql = "WHERE " + " AND ".join(where_clauses)

    with get_connection() as conn:
        _sync_expired_vouchers(conn)
        rows = conn.execute(
            f"""
            SELECT
                {_USER_VOUCHER_SELECT_SQL}
            {_USER_VOUCHER_FROM_SQL}
            {where_sql}
            ORDER BY
                CASE uv.status
                    WHEN 'active' THEN 0
                    WHEN 'redeemed' THEN 1
                    WHEN 'expired' THEN 2
                    ELSE 3
                END,
                uv.claimed_at DESC
            """,
            params,
        ).fetchall()

    return {
        "items": [_row_to_voucher(r) for r in rows],
        "total": len(rows),
    }


@app.get("/api/vouchers/{voucher_id}", response_model=VoucherResponse)
def get_voucher_detail(
    voucher_id: int,
    current_user: dict = Depends(get_current_user),
):
    with get_connection() as conn:
        _sync_expired_vouchers(conn)
        row = conn.execute(
            f"""
            SELECT
                {_USER_VOUCHER_SELECT_SQL}
            {_USER_VOUCHER_FROM_SQL}
            WHERE uv.id = %s AND uv.user_id = %s
            """,
            (voucher_id, current_user["id"]),
        ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Voucher tidak ditemukan.")
    return _row_to_voucher(row)


@app.post("/api/vouchers/{voucher_id}/redeem", response_model=VoucherResponse)
def redeem_voucher(
    voucher_id: int,
    current_user: dict = Depends(get_current_user),
):
    """Legacy customer self-redeem endpoint disabled after migration to cashier redeem."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "Penukaran voucher hanya dapat dilakukan oleh petugas kasir. "
            "Silakan tunjukkan kode voucher Anda di kasir."
        ),
    )


@app.get("/api/stats/impact")
def get_customer_impact(current_user: dict = Depends(get_current_user)):
    with get_connection() as conn:
        _sync_expired_vouchers(conn)
        rows = conn.execute(
            """
            SELECT uv.status, uv.price_paid, p.price AS normal_price, p.category
            FROM user_vouchers uv
            JOIN users u ON u.id = uv.user_id
            JOIN flash_sales fs
              ON fs.id = uv.flash_sale_id
             AND fs.product_id = uv.product_id
             AND fs.tenant_id = uv.tenant_id
            JOIN products p
              ON p.id = uv.product_id
             AND p.tenant_id = uv.tenant_id
            WHERE uv.user_id = %s
            """,
            (current_user["id"],),
        ).fetchall()

    total_vouchers = len(rows)
    active_count = sum(1 for r in rows if r["status"] == "active")
    used_count = sum(1 for r in rows if r["status"] == "redeemed")
    saved_money = sum(
        max(0, int(r["normal_price"]) - int(r["price_paid"]))
        for r in rows
        if r["status"] in ("active", "redeemed")
    )
    # Estimated ~0.85 kg CO2e prevented per surplus meal rescued
    rescued_meals = sum(1 for r in rows if r["status"] in ("active", "redeemed"))
    co2_saved_kg = round(rescued_meals * 0.85, 2)

    by_category = {"Makanan": 0, "Minuman": 0, "Jajanan": 0}
    for r in rows:
        if r["category"] in by_category:
            by_category[r["category"]] += 1

    return {
        "total_vouchers": total_vouchers,
        "active_count": active_count,
        "used_count": used_count,
        "rescued_meals": rescued_meals,
        "saved_money": saved_money,
        "co2_saved_kg": co2_saved_kg,
        "category_breakdown": [
            {"category": k, "jumlah": v} for k, v in by_category.items()
        ],
    }

app.include_router(kasir_router)
app.include_router(penjual_router)

_KASIR_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend" / "kasir"
_KASIR_ALLOWED_PAGES = {
    "login.html",
    "dashboard.html",
    "tenant.html",
    "transaksi.html",
    "voucher.html",
}


def _serve_kasir_html(filename: str) -> FileResponse:
    if filename not in _KASIR_ALLOWED_PAGES:
        raise HTTPException(status_code=404, detail="Halaman tidak ditemukan.")
    file_path = _KASIR_FRONTEND_DIR / "pages" / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Halaman tidak ditemukan.")
    return FileResponse(
        file_path,
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


if _KASIR_FRONTEND_DIR.is_dir():
    app.mount("/css", StaticFiles(directory=_KASIR_FRONTEND_DIR / "css"), name="kasir-css")
    app.mount("/js", StaticFiles(directory=_KASIR_FRONTEND_DIR / "js"), name="kasir-js")
    app.mount("/assets", StaticFiles(directory=_KASIR_FRONTEND_DIR / "assets"), name="kasir-assets")


@app.get("/", include_in_schema=False)
def kasir_root_redirect():
    return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)


@app.get("/login", include_in_schema=False)
def kasir_login_page():
    return _serve_kasir_html("login.html")


@app.get("/dashboard", include_in_schema=False)
def kasir_dashboard_page():
    return _serve_kasir_html("dashboard.html")


@app.get("/pages/{page_name}", include_in_schema=False)
def kasir_subpage(page_name: str):
    return _serve_kasir_html(page_name)


# =============================================
# FRONTEND PENJUAL
# Satu domain dengan backend Kasir.
# =============================================

_SELLER_FRONTEND_DIR = (
    Path(__file__).resolve().parents[2]
    / "frontend"
    / "penjual"
)

if _SELLER_FRONTEND_DIR.is_dir():
    app.mount(
        "/penjual",
        StaticFiles(directory=_SELLER_FRONTEND_DIR),
        name="seller-frontend"
    )
