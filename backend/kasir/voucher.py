
from fastapi import APIRouter, Depends, HTTPException

from .auth import require_kasir
from .schemas import ValidasiVoucher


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


def get_vouchers(orders):
    result = []

    for id, name, code, percent in VOUCHERS:
        limit = 30

        used = sum(
            1 for order in orders
            if order.get("voucher") == code
        )

        remaining = max(0, limit - used)

        result.append({
            "id": id,
            "name": name,
            "code": code,
            "percent": percent,
            "limit": limit,
            "used": used,
            "remaining": remaining,
            "status": (
                "active" if remaining > 0
                else "exhausted"
            )
        })

    return result


def get_voucher_overview(orders):
    vouchers = get_vouchers(orders)

    codes = {v["code"] for v in vouchers}

    voucher_orders = [
        order for order in orders
        if order.get("voucher") in codes
    ]

    return {
        "summary": {
            "totalDiscount": sum(
                order.get("discount", 0)
                for order in voucher_orders
            ),
            "activeVouchers": sum(
                v["status"] == "active"
                for v in vouchers
            ),
            "totalUsed": len(voucher_orders),
            "remainingQuota": sum(
                v["remaining"] for v in vouchers
            )
        },
        "vouchers": vouchers
    }
