
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.database import get_connection

from .auth import require_penjual, get_seller_scope
from .schemas import (
    ProductCreate,
    ProductUpdate,
    ProductionCreate,
    FlashSaleCreate,
    FlashSaleUpdate,
    PredictionRequest,
)
from .store import seller_store
from .ml_model import predict_production


router = APIRouter(
    prefix="/api/penjual",
    tags=["Penjual"],
)


def seller_context(user: dict) -> int:
    return get_seller_scope(user)


def get_owned_product(tenant_id: int, product_id: int):
    product = seller_store.get_product(tenant_id, product_id)

    if not product:
        raise HTTPException(404, "Produk tidak ditemukan.")

    return product


@router.get("/health")
def seller_health():
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()

        return {
            "status": "ok",
            "service": "sisarasa-seller-api",
            "storage": "supabase-postgresql",
            "database_connected": True,
        }
    except Exception:
        raise HTTPException(
            503,
            "Koneksi database gagal.",
        )


@router.get("/me")
def seller_me(
    current_user: dict = Depends(require_penjual),
):
    tenant_id = seller_context(current_user)

    with get_connection() as conn:
        tenant = conn.execute(
            """
            SELECT id, code, name
            FROM tenants
            WHERE id = %s
            """,
            (tenant_id,),
        ).fetchone()

    if not tenant:
        raise HTTPException(404, "Tenant tidak ditemukan.")

    return {
        "user": {
            "id": current_user["id"],
            "name": current_user["name"],
            "email": current_user.get("email"),
            "username": current_user.get("username"),
            "phone": current_user.get("phone"),
            "role": current_user["role"],
            "tenantId": tenant_id,
            "tenantName": tenant["name"],
        }
    }


@router.post("/logout")
def seller_logout(
    current_user: dict = Depends(require_penjual),
):
    return {"message": "Logout berhasil."}


# =========================================
# MENU
# =========================================

@router.get("/menu")
def get_menu(
    current_user: dict = Depends(require_penjual),
):
    return seller_store.get_products(seller_context(current_user))


@router.post("/menu", status_code=status.HTTP_201_CREATED)
def create_menu(
    payload: ProductCreate,
    current_user: dict = Depends(require_penjual),
):
    tenant_id = seller_context(current_user)

    try:
        return seller_store.create_product(tenant_id, payload)
    except Exception:
        raise HTTPException(400, "Gagal menyimpan produk.")


@router.put("/menu/{product_id}")
def update_menu(
    product_id: int,
    payload: ProductUpdate,
    current_user: dict = Depends(require_penjual),
):
    product = seller_store.update_product(
        seller_context(current_user),
        product_id,
        payload,
    )

    if not product:
        raise HTTPException(404, "Produk tidak ditemukan.")

    return product


@router.delete("/menu/{product_id}")
def delete_menu(
    product_id: int,
    current_user: dict = Depends(require_penjual),
):
    success = seller_store.delete_product(
        seller_context(current_user),
        product_id,
    )

    if not success:
        raise HTTPException(404, "Produk tidak ditemukan.")

    return {"message": "Produk berhasil dinonaktifkan."}


# =========================================
# PRODUKSI
# =========================================

@router.get("/produksi")
def get_produksi(
    current_user: dict = Depends(require_penjual),
):
    return seller_store.get_productions(
        seller_context(current_user)
    )


@router.post(
    "/produksi",
    status_code=status.HTTP_201_CREATED,
)
def create_produksi(
    payload: ProductionCreate,
    current_user: dict = Depends(require_penjual),
):
    tenant_id = seller_context(current_user)

    record_id = seller_store.create_production(
        tenant_id,
        payload,
    )

    if record_id is None:
        raise HTTPException(404, "Produk tidak ditemukan.")

    return {
        "id": record_id,
        "message": "Data produksi berhasil disimpan.",
    }


# =========================================
# PENJUALAN
# =========================================

@router.get("/penjualan")
def get_penjualan(
    from_date: Optional[date] = Query(default=None, alias="from"),
    to_date: Optional[date] = Query(default=None, alias="to"),
    current_user: dict = Depends(require_penjual),
):
    if from_date and to_date and from_date > to_date:
        raise HTTPException(
            400,
            "Tanggal awal tidak boleh melewati tanggal akhir.",
        )

    return seller_store.get_sales_history(
        seller_context(current_user),
        from_date=from_date,
        to_date=to_date,
    )


# =========================================
# FLASH SALE
# =========================================

@router.get("/flash-sale")
def get_flash_sales(
    current_user: dict = Depends(require_penjual),
):
    return seller_store.get_flash_sales(
        seller_context(current_user)
    )


@router.post(
    "/flash-sale",
    status_code=status.HTTP_201_CREATED,
)
def create_flash_sale(
    payload: FlashSaleCreate,
    current_user: dict = Depends(require_penjual),
):
    tenant_id = seller_context(current_user)
    product = get_owned_product(tenant_id, payload.productId)

    if payload.discountPrice >= Decimal(str(product["price"])):
        raise HTTPException(
            400,
            "Harga diskon harus lebih rendah dari harga normal.",
        )

    if (
        payload.bestBefore
        and payload.bestBefore < payload.startAt.date()
    ):
        raise HTTPException(
            400,
            "Tanggal best before tidak valid.",
        )

    try:
        return seller_store.create_flash_sale(
            tenant_id,
            payload,
            product,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.patch("/flash-sale/{flash_sale_id}")
def update_flash_sale(
    flash_sale_id: int,
    payload: FlashSaleUpdate,
    current_user: dict = Depends(require_penjual),
):
    result = seller_store.update_flash_sale(
        seller_context(current_user),
        flash_sale_id,
        payload.active,
    )

    if not result:
        raise HTTPException(404, "Flash Sale tidak ditemukan.")

    return result


# =========================================
# DASHBOARD
# =========================================

@router.get("/dashboard")
def get_dashboard(
    current_user: dict = Depends(require_penjual),
):
    data = seller_store.get_dashboard_data(
        seller_context(current_user)
    )

    products = data["products"]
    sales = data["sales"]
    productions = data["production"]

    total_revenue = sum(item["total"] for item in sales)
    total_sold = sum(item["quantity"] for item in sales)

    today = date.today().isoformat()

    today_sales = [
        item for item in sales
        if item["date"][:10] == today
    ]

    daily = {}

    for item in sales:
        day = item["date"][:10]

        if day not in daily:
            daily[day] = {
                "date": day,
                "revenue": 0,
                "sold": 0,
            }

        daily[day]["revenue"] += item["total"]
        daily[day]["sold"] += item["quantity"]

    sales_chart = sorted(
        daily.values(),
        key=lambda item: item["date"],
    )[-14:]

    return {
        "summary": {
            "totalProducts": sum(
                1 for p in products if p["available"]
            ),
            "revenue": total_revenue,
            "totalSold": total_sold,
            "remainingFood": sum(
                item["leftover"] for item in productions
            ),
            "todayRevenue": sum(
                item["total"] for item in today_sales
            ),
            "sales": sales,
        },
        "products": products,
        "production": productions[:10],
        "salesChart": sales_chart,
        "flashSales": data["flashSales"],
        "demo": False,
    }


# =========================================
# PREDIKSI PRODUKSI
# =========================================

@router.post("/prediksi")
def predict(
    payload: PredictionRequest,
    current_user: dict = Depends(require_penjual),
):
    tenant_id = seller_context(current_user)

    product = get_owned_product(
        tenant_id,
        payload.productId,
    )

    history = seller_store.get_sales_history(
        tenant_id,
        product_id=payload.productId,
    )

    prediction_history = [
        {
            "date": item["date"][:10],
            "quantity": item["quantity"],
        }
        for item in history
    ]

    prediction = predict_production(
        history=prediction_history,
        target_date=payload.date,
        current_produced=payload.produced,
    )

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO prediction_logs (
                tenant_id,
                product_id,
                target_date,
                predicted_quantity,
                recommended_production,
                model_name,
                created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
            """,
            (
                tenant_id,
                payload.productId,
                payload.date,
                prediction["forecast_sales"],
                prediction["recommended_production"],
                prediction["model"],
            ),
        )
        conn.commit()

    return {
        "product_id": product["id"],
        "product_name": product["name"],
        "category": product["category"],
        "current_sold": payload.sold,
        "target_date": payload.date.isoformat(),
        "dataset": "cashier_transaction_history",
        **prediction,
    }
