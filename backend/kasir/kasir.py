
from fastapi import APIRouter, Depends, HTTPException

from backend.database import get_connection
from .auth import require_kasir


router = APIRouter(tags=["Kasir"])


@router.get("/tenants")
def get_tenants(user=Depends(require_kasir)):
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, code, name,
                   description, address, open_hours
            FROM tenants
            ORDER BY id
        """).fetchall()

        return [dict(row) for row in rows]


@router.get("/tenants/{tenant_id}/products")
def get_products(
    tenant_id: int,
    user=Depends(require_kasir)
):
    with get_connection() as conn:
        tenant = conn.execute(
            "SELECT id FROM tenants WHERE id = %s",
            (tenant_id,)
        ).fetchone()

        if tenant is None:
            raise HTTPException(
                404, "Tenant tidak ditemukan."
            )

        rows = conn.execute("""
            SELECT id,
                   tenant_id AS "tenantId",
                   name,
                   category,
                   description,
                   price,
                   image_url AS image
            FROM products
            WHERE tenant_id = %s
            ORDER BY id
        """, (tenant_id,)).fetchall()

        return [dict(row) for row in rows]


@router.get("/tenant")
def get_tenant_dashboard(user=Depends(require_kasir)):
    """Return tenant dashboard metrics from PostgreSQL."""
    with get_connection() as conn:
        rows = conn.execute("""
            WITH today AS (
                SELECT
                    (NOW() AT TIME ZONE 'Asia/Jakarta')::date AS today_date
            ),
            pos_tx AS (
                SELECT
                    id,
                    COALESCE(paid_at, created_at) AS effective_at
                FROM transactions
                WHERE transaction_type = 'pos_sale'
                  AND payment_status = 'paid'
                  AND status = 'completed'
            ),
            flash_stock AS (
                SELECT
                    product_id,
                    tenant_id,
                    COALESCE(SUM(remaining_stock), 0) AS allocated_stock
                FROM flash_sales
                WHERE is_active = TRUE
                  AND starts_at <= NOW()
                  AND ends_at >= NOW()
                  AND remaining_stock > 0
                  AND (best_before IS NULL OR best_before >= CURRENT_DATE)
                GROUP BY product_id, tenant_id
            ),
            product_sales AS (
                SELECT
                    ti.product_id,
                    ti.tenant_id,
                    COUNT(DISTINCT pt.id) AS transactions,
                    COALESCE(SUM(ti.quantity), 0) AS sold_today,
                    COALESCE(SUM(ti.subtotal), 0) AS revenue
                FROM transaction_items ti
                JOIN pos_tx pt ON pt.id = ti.transaction_id
                CROSS JOIN today d
                WHERE (pt.effective_at AT TIME ZONE 'Asia/Jakarta')::date
                    = d.today_date
                GROUP BY ti.product_id, ti.tenant_id
            ),
            tenant_sales AS (
                SELECT
                    ti.tenant_id,
                    COUNT(DISTINCT pt.id) AS transactions,
                    COALESCE(SUM(ti.quantity), 0) AS sold_today,
                    COALESCE(SUM(ti.subtotal), 0) AS revenue
                FROM transaction_items ti
                JOIN pos_tx pt ON pt.id = ti.transaction_id
                CROSS JOIN today d
                WHERE (pt.effective_at AT TIME ZONE 'Asia/Jakarta')::date
                    = d.today_date
                GROUP BY ti.tenant_id
            ),
            hourly_sales AS (
                SELECT
                    ti.tenant_id,
                    EXTRACT(
                        HOUR FROM pt.effective_at AT TIME ZONE 'Asia/Jakarta'
                    )::integer AS hour,
                    COALESCE(SUM(ti.subtotal), 0) AS revenue
                FROM transaction_items ti
                JOIN pos_tx pt ON pt.id = ti.transaction_id
                CROSS JOIN today d
                WHERE (pt.effective_at AT TIME ZONE 'Asia/Jakarta')::date
                    = d.today_date
                GROUP BY ti.tenant_id, hour
            )
            SELECT
                t.id AS tenant_id,
                t.name AS tenant_name,
                p.id AS product_id,
                p.name AS product_name,
                p.price,
                p.image_url,
                p.stock,
                COALESCE(fs.allocated_stock, 0) AS allocated_stock,
                GREATEST(
                    p.stock - COALESCE(fs.allocated_stock, 0),
                    0
                ) AS normal_stock,
                COALESCE(ps.transactions, 0) AS product_transactions,
                COALESCE(ps.sold_today, 0) AS product_sold_today,
                COALESCE(ps.revenue, 0) AS product_revenue,
                COALESCE(ts.transactions, 0) AS tenant_transactions,
                COALESCE(ts.sold_today, 0) AS tenant_sold_today,
                COALESCE(ts.revenue, 0) AS tenant_revenue,
                COALESCE((
                    SELECT SUM(GREATEST(
                        p2.stock - COALESCE(fs2.allocated_stock, 0), 0
                    ))
                    FROM products p2
                    LEFT JOIN flash_stock fs2
                      ON fs2.product_id = p2.id
                     AND fs2.tenant_id = p2.tenant_id
                    WHERE p2.tenant_id = t.id
                      AND p2.is_available = TRUE
                ), 0) AS tenant_remaining_stock,
                TO_CHAR(d.today_date, 'YYYY-MM-DD') AS today_date
            FROM tenants t
            CROSS JOIN today d
            LEFT JOIN tenant_sales ts ON ts.tenant_id = t.id
            LEFT JOIN products p
              ON p.tenant_id = t.id
             AND p.is_available = TRUE
            LEFT JOIN flash_stock fs
              ON fs.product_id = p.id
             AND fs.tenant_id = p.tenant_id
            LEFT JOIN product_sales ps
              ON ps.product_id = p.id
             AND ps.tenant_id = p.tenant_id
            ORDER BY t.id, p.id
        """).fetchall()

        chart_rows = conn.execute("""
            WITH pos_tx AS (
                SELECT
                    id,
                    COALESCE(paid_at, created_at) AS effective_at
                FROM transactions
                WHERE transaction_type = 'pos_sale'
                  AND payment_status = 'paid'
                  AND status = 'completed'
            )
            SELECT
                ti.tenant_id,
                EXTRACT(
                    HOUR FROM pt.effective_at AT TIME ZONE 'Asia/Jakarta'
                )::integer AS hour,
                COALESCE(SUM(ti.subtotal), 0) AS revenue
            FROM transaction_items ti
            JOIN pos_tx pt ON pt.id = ti.transaction_id
            WHERE (pt.effective_at AT TIME ZONE 'Asia/Jakarta')::date
                = (NOW() AT TIME ZONE 'Asia/Jakarta')::date
            GROUP BY ti.tenant_id, hour
        """).fetchall()

    tenants = {}

    for row in rows:
        tenant_id = int(row["tenant_id"])

        if tenant_id not in tenants:
            tenants[tenant_id] = {
                "id": tenant_id,
                "name": row["tenant_name"] or "",
                "revenue": int(row["tenant_revenue"]),
                "transactions": int(row["tenant_transactions"]),
                "soldToday": int(row["tenant_sold_today"]),
                "remainingStock": int(row["tenant_remaining_stock"]),
                "revenueChart": [
                    {"label": f"{hour:02d}:00", "value": 0}
                    for hour in range(24)
                ],
                "products": [],
            }

        if row["product_id"] is not None:
            tenants[tenant_id]["products"].append({
                "id": int(row["product_id"]),
                "name": row["product_name"] or "",
                "image": row["image_url"] or "",
                "price": int(row["price"]),
                "transactions": int(row["product_transactions"]),
                "soldToday": int(row["product_sold_today"]),
                "stock": int(row["normal_stock"]),
                "revenue": int(row["product_revenue"]),
            })

    for row in chart_rows:
        tenant_id = int(row["tenant_id"])
        if tenant_id in tenants:
            hour = int(row["hour"])
            tenants[tenant_id]["revenueChart"][hour]["value"] = int(
                row["revenue"]
            )

    return {
        "date": rows[0]["today_date"] if rows else None,
        "tenants": list(tenants.values()),
    }
