from fastapi import APIRouter, Depends

from backend.database import get_connection
from .auth import require_kasir


router = APIRouter(tags=["Dashboard Kasir"])

_CATEGORY_EMOJI = {
    "Makanan": "🍽️",
    "Minuman": "🥤",
    "Jajanan": "🥟",
}


@router.get("/dashboard")
def get_dashboard(user=Depends(require_kasir)):
    """Return read-only cashier dashboard metrics, tenant breakdown, and top menus from PostgreSQL."""
    with get_connection() as conn:
        summary_row = conn.execute(
            """
            WITH pos_tx AS (
                SELECT
                    id,
                    total_amount,
                    COALESCE(paid_at, created_at) AS effective_at
                FROM transactions
                WHERE transaction_type = 'pos_sale'
                  AND payment_status = 'paid'
                  AND status = 'completed'
            ),
            pos_normal AS (
                SELECT
                    COALESCE(SUM(ti.subtotal), 0) AS normal_revenue
                FROM transaction_items ti
                JOIN pos_tx pt ON pt.id = ti.transaction_id
                WHERE ti.flash_sale_id IS NULL
            ),
            voucher_stats AS (
                SELECT COUNT(*) AS active_vouchers
                FROM user_vouchers
                WHERE status = 'active'
                  AND expires_at >= NOW()
            )
            SELECT
                (SELECT COUNT(*) FROM pos_tx) AS total_transactions,
                (
                    SELECT COUNT(*)
                    FROM pos_tx
                    WHERE (effective_at AT TIME ZONE 'Asia/Jakarta')::date
                        = (NOW() AT TIME ZONE 'Asia/Jakarta')::date
                ) AS today_transactions,
                (SELECT COALESCE(SUM(total_amount), 0) FROM pos_tx) AS total_revenue,
                (
                    SELECT COALESCE(SUM(total_amount), 0)
                    FROM pos_tx
                    WHERE (effective_at AT TIME ZONE 'Asia/Jakarta')::date
                        = (NOW() AT TIME ZONE 'Asia/Jakarta')::date
                ) AS today_revenue,
                (SELECT normal_revenue FROM pos_normal) AS normal_revenue,
                (SELECT active_vouchers FROM voucher_stats) AS active_vouchers,
                TO_CHAR((NOW() AT TIME ZONE 'Asia/Jakarta')::date, 'YYYY-MM-DD') AS today_date
            """
        ).fetchone()

        tenant_rows = conn.execute(
            """
            WITH pos_tx AS (
                SELECT
                    id,
                    COALESCE(paid_at, created_at) AS effective_at
                FROM transactions
                WHERE transaction_type = 'pos_sale'
                  AND payment_status = 'paid'
                  AND status = 'completed'
            ),
            tenant_sales AS (
                SELECT
                    ti.tenant_id,
                    COUNT(DISTINCT pt.id) AS transactions,
                    COUNT(DISTINCT pt.id) FILTER (
                        WHERE (pt.effective_at AT TIME ZONE 'Asia/Jakarta')::date
                            = (NOW() AT TIME ZONE 'Asia/Jakarta')::date
                    ) AS today_transactions,
                    COALESCE(SUM(ti.subtotal), 0) AS revenue,
                    COALESCE(SUM(ti.subtotal) FILTER (
                        WHERE (pt.effective_at AT TIME ZONE 'Asia/Jakarta')::date
                            = (NOW() AT TIME ZONE 'Asia/Jakarta')::date
                    ), 0) AS today_revenue,
                    COALESCE(SUM(ti.subtotal) FILTER (
                        WHERE ti.flash_sale_id IS NULL
                    ), 0) AS normal_revenue
                FROM transaction_items ti
                JOIN pos_tx pt ON pt.id = ti.transaction_id
                GROUP BY ti.tenant_id
            ),
            tenant_stock AS (
                SELECT
                    tenant_id,
                    COALESCE(SUM(stock), 0) AS total_stock
                FROM products
                WHERE is_available = TRUE
                GROUP BY tenant_id
            )
            SELECT
                t.id,
                t.code,
                t.name,
                COALESCE(ts.transactions, 0) AS transactions,
                COALESCE(ts.today_transactions, 0) AS today_transactions,
                COALESCE(ts.revenue, 0) AS revenue,
                COALESCE(ts.today_revenue, 0) AS today_revenue,
                COALESCE(ts.normal_revenue, 0) AS normal_revenue,
                COALESCE(stk.total_stock, 0) AS stock
            FROM tenants t
            LEFT JOIN tenant_sales ts ON ts.tenant_id = t.id
            LEFT JOIN tenant_stock stk ON stk.tenant_id = t.id
            ORDER BY t.id ASC
            """
        ).fetchall()

        menu_rows = conn.execute(
            """
            WITH pos_item_sales AS (
                SELECT
                    ti.product_id,
                    ti.tenant_id,
                    COALESCE(SUM(ti.quantity), 0) AS sold
                FROM transaction_items ti
                JOIN transactions tx ON tx.id = ti.transaction_id
                WHERE tx.transaction_type = 'pos_sale'
                  AND tx.payment_status = 'paid'
                  AND tx.status = 'completed'
                GROUP BY ti.product_id, ti.tenant_id
            )
            SELECT
                p.id,
                p.tenant_id,
                t.name AS tenant_name,
                p.name,
                p.category,
                p.price,
                p.stock,
                p.image_url,
                p.is_featured,
                COALESCE(pis.sold, 0) AS sold
            FROM products p
            JOIN tenants t ON t.id = p.tenant_id
            LEFT JOIN pos_item_sales pis
              ON pis.product_id = p.id
             AND pis.tenant_id = p.tenant_id
            WHERE p.is_available = TRUE
            ORDER BY COALESCE(pis.sold, 0) DESC, p.is_featured DESC, p.id ASC
            LIMIT 6
            """
        ).fetchall()

    return {
        "demo": False,
        "date": summary_row["today_date"],
        "summary": {
            "transactions": int(summary_row["total_transactions"]),
            "todayTransactions": int(summary_row["today_transactions"]),
            "revenue": int(summary_row["total_revenue"]),
            "todayRevenue": int(summary_row["today_revenue"]),
            "normalRevenue": int(summary_row["normal_revenue"]),
            "activeVouchers": int(summary_row["active_vouchers"]),
        },
        "tenants": [
            {
                "id": int(row["id"]),
                "code": row["code"] or "",
                "name": row["name"] or "",
                "transactions": int(row["transactions"]),
                "todayTransactions": int(row["today_transactions"]),
                "revenue": int(row["revenue"]),
                "todayRevenue": int(row["today_revenue"]),
                "normalRevenue": int(row["normal_revenue"]),
                "stock": int(row["stock"]),
            }
            for row in tenant_rows
        ],
        "menus": [
            {
                "id": int(row["id"]),
                "tenantId": int(row["tenant_id"]),
                "tenant": row["tenant_name"] or "",
                "name": row["name"] or "",
                "category": row["category"] or "",
                "price": int(row["price"]),
                "stock": int(row["stock"]),
                "sold": int(row["sold"]),
                "image": row["image_url"] or "",
                "emoji": _CATEGORY_EMOJI.get(row["category"], "🍽️"),
                "isFeatured": bool(row["is_featured"]),
                "source": "",
                "credit": "",
            }
            for row in menu_rows
        ],
    }
