
from fastapi import APIRouter, Depends

from backend.database import get_connection
from .auth import require_kasir


router = APIRouter(tags=["Voucher Kasir"])

VOUCHERS = [
    (1, "Flash Sale", "SISA20", 20),
    (2, "Green Deals", "GREEN15", 15),
    (3, "Hemat Makan", "HEMAT10", 10),
    (4, "Food Rescue", "RESCUE25", 25),
    (5, "Special Deal", "SPECIAL30", 30),
    (6, "Lunch Deals", "LUNCH15", 15),
    (7, "Surplus Saver", "SURPLUS20", 20),
    (8, "SisaRasa Deals", "RASA10", 10),
]

VOUCHER_LIMIT = 30


def get_vouchers(conn):
    rows = conn.execute(
        """
        SELECT
            voucher_code,
            COUNT(*) AS used,
            COALESCE(SUM(discount_amount), 0) AS total_discount
        FROM transactions
        WHERE transaction_type = 'pos_sale'
          AND payment_status = 'paid'
          AND status = 'completed'
          AND voucher_code IS NOT NULL
        GROUP BY voucher_code
        """
    ).fetchall()

    usage = {
        row["voucher_code"]: {
            "used": int(row["used"]),
            "discount": int(row["total_discount"]),
        }
        for row in rows
    }

    result = []

    for voucher_id, name, code, percent in VOUCHERS:
        used = usage.get(code, {}).get("used", 0)
        remaining = max(0, VOUCHER_LIMIT - used)

        result.append({
            "id": voucher_id,
            "name": name,
            "code": code,
            "percent": percent,
            "limit": VOUCHER_LIMIT,
            "used": used,
            "remaining": remaining,
            "status": "active" if remaining > 0 else "exhausted",
        })

    return result


def get_voucher_overview(conn):
    vouchers = get_vouchers(conn)

    summary_row = conn.execute(
        """
        SELECT
            COALESCE(SUM(discount_amount), 0) AS total_discount,
            COUNT(*) AS total_used
        FROM transactions
        WHERE transaction_type = 'pos_sale'
          AND payment_status = 'paid'
          AND status = 'completed'
          AND voucher_code IS NOT NULL
        """
    ).fetchone()

    return {
        "summary": {
            "totalDiscount": int(summary_row["total_discount"]),
            "activeVouchers": sum(
                voucher["status"] == "active"
                for voucher in vouchers
            ),
            "totalUsed": int(summary_row["total_used"]),
            "remainingQuota": sum(
                voucher["remaining"]
                for voucher in vouchers
            ),
        },
        "vouchers": vouchers,
    }


@router.get("/vouchers")
def get_cashier_vouchers(user=Depends(require_kasir)):
    with get_connection() as conn:
        return get_voucher_overview(conn)
