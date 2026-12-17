"""Shared Supabase PostgreSQL helpers for SisaRasa vouchers."""

from __future__ import annotations

from datetime import date, datetime
from datetime import time as dt_time
import secrets
import string
from typing import Any, Optional
from zoneinfo import ZoneInfo

from backend.database import get_connection
from backend.pengguna.schemas import VoucherResponse

WIB_TIMEZONE = ZoneInfo("Asia/Jakarta")

_VOUCHER_STATUS_MAP = {
    "active": "Aktif",
    "redeemed": "Digunakan",
    "expired": "Kedaluwarsa",
    "cancelled": "Dibatalkan",
}

_VOUCHER_STATUS_FROM_INPUT = {
    **{label.lower(): db_val for db_val, label in _VOUCHER_STATUS_MAP.items()},
    **{db_val: db_val for db_val in _VOUCHER_STATUS_MAP},
}

_USER_VOUCHER_SELECT_SQL = """
    uv.id,
    uv.user_id,
    uv.flash_sale_id,
    uv.product_id,
    uv.tenant_id,
    t.code AS tenant_code,
    t.name AS tenant_name,
    t.address AS tenant_address,
    t.open_hours AS tenant_open_hours,
    p.name AS product_name,
    p.category AS product_category,
    p.description AS product_description,
    p.image_url,
    p.price AS normal_price,
    uv.voucher_code,
    uv.price_paid,
    fs.best_before,
    uv.expires_at,
    uv.status,
    uv.claimed_at,
    uv.redeemed_at AS used_at
"""

_USER_VOUCHER_FROM_SQL = """
    FROM user_vouchers uv
    JOIN users u ON u.id = uv.user_id
    JOIN products p ON p.id = uv.product_id AND p.tenant_id = uv.tenant_id
    JOIN tenants t ON t.id = uv.tenant_id
    JOIN flash_sales fs
      ON fs.id = uv.flash_sale_id
     AND fs.product_id = uv.product_id
     AND fs.tenant_id = uv.tenant_id
"""


def _map_voucher_status(db_status: Optional[str]) -> str:
    """Map Supabase user_vouchers status values to frontend display labels."""
    if not db_status:
        return "Aktif"
    return _VOUCHER_STATUS_MAP.get(str(db_status).strip().lower(), str(db_status))


def _calculate_voucher_expires_at(
    best_before: Optional[date | datetime | str],
    ends_at: datetime | str,
) -> datetime:
    """Return voucher expiration at 23:59:59 WIB from best_before or flash_sales.ends_at."""
    if best_before is not None:
        if isinstance(best_before, datetime):
            target_date = (
                best_before.astimezone(WIB_TIMEZONE).date()
                if best_before.tzinfo is not None
                else best_before.date()
            )
        elif isinstance(best_before, date):
            target_date = best_before
        else:
            target_date = datetime.fromisoformat(str(best_before)).date()
    else:
        if isinstance(ends_at, datetime):
            ends_dt = ends_at
        else:
            ends_dt = datetime.fromisoformat(str(ends_at).replace("Z", "+00:00"))
        if ends_dt.tzinfo is None:
            ends_dt = ends_dt.replace(tzinfo=WIB_TIMEZONE)
        else:
            ends_dt = ends_dt.astimezone(WIB_TIMEZONE)
        target_date = ends_dt.date()

    return datetime.combine(target_date, dt_time(23, 59, 59), tzinfo=WIB_TIMEZONE)


def _format_date_iso(value: Optional[date | datetime | str]) -> str:
    """Convert DATE/DATETIME/string value into YYYY-MM-DD string or empty string."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _format_datetime_iso(value: Optional[datetime | str]) -> str:
    """Convert TIMESTAMPTZ/string value into ISO 8601 string in WIB when timezone-aware."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(WIB_TIMEZONE).isoformat()
        return value.isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _sync_expired_vouchers(conn) -> int:
    """Expire active vouchers past expires_at and idempotently restore product and flash sale stock."""
    with conn.transaction():
        expired_rows = conn.execute(
            """
            UPDATE user_vouchers
            SET status = 'expired'
            WHERE status = 'active'
              AND expires_at < NOW()
            RETURNING id, flash_sale_id, product_id, tenant_id
            """
        ).fetchall()

        if not expired_rows:
            return 0

        product_counts: dict[tuple[int, int], int] = {}
        flash_sale_counts: dict[tuple[int, int, int], int] = {}
        for row in expired_rows:
            p_key = (int(row["product_id"]), int(row["tenant_id"]))
            fs_key = (
                int(row["flash_sale_id"]),
                int(row["product_id"]),
                int(row["tenant_id"]),
            )
            product_counts[p_key] = product_counts.get(p_key, 0) + 1
            flash_sale_counts[fs_key] = flash_sale_counts.get(fs_key, 0) + 1

        for (product_id, tenant_id), qty in sorted(product_counts.items()):
            conn.execute(
                """
                UPDATE products
                SET stock = stock + %s,
                    updated_at = NOW()
                WHERE id = %s AND tenant_id = %s
                """,
                (qty, product_id, tenant_id),
            )

        for (flash_sale_id, product_id, tenant_id), qty in sorted(flash_sale_counts.items()):
            conn.execute(
                """
                UPDATE flash_sales
                SET remaining_stock = remaining_stock + %s,
                    updated_at = NOW()
                WHERE id = %s AND product_id = %s AND tenant_id = %s
                """,
                (qty, flash_sale_id, product_id, tenant_id),
            )

    return len(expired_rows)


def _generate_unique_voucher_code(conn=None, tenant_code: str = "SR") -> str:
    """Generate a unique SR-prefixed voucher code checked against user_vouchers."""
    prefix = "".join(ch for ch in (tenant_code or "").upper() if ch.isalnum())[:4] or "SR"
    alphabet = string.ascii_uppercase + string.digits

    def _pick_from(active_conn) -> str:
        for _ in range(20):
            suffix = "".join(secrets.choice(alphabet) for _ in range(4))
            mid = "".join(secrets.choice(string.digits) for _ in range(4))
            code = f"SR-{prefix}-{mid}{suffix[:2]}"
            exists = active_conn.execute(
                "SELECT 1 FROM user_vouchers WHERE voucher_code = %s",
                (code,),
            ).fetchone()
            if not exists:
                return code
        return f"SR-{secrets.token_hex(4).upper()}"

    if conn is not None:
        return _pick_from(conn)

    with get_connection() as active_conn:
        return _pick_from(active_conn)


def _row_to_voucher_dict(row: dict[str, Any]) -> dict[str, Any]:
    """Extract normalized VoucherResponse fields from a PostgreSQL dict_row."""
    raw_used_at = row["used_at"] if "used_at" in row else row.get("redeemed_at")
    used_at = _format_datetime_iso(raw_used_at) if raw_used_at is not None else None

    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "flash_sale_id": int(row["flash_sale_id"]),
        "product_id": int(row["product_id"]),
        "tenant_id": int(row["tenant_id"]),
        "tenant_code": row["tenant_code"] or "",
        "tenant_name": row["tenant_name"] or "",
        "tenant_address": row["tenant_address"] or "",
        "tenant_open_hours": row["tenant_open_hours"] or "",
        "product_name": row["product_name"] or "",
        "product_category": row["product_category"] or "",
        "product_description": row["product_description"] or "",
        "image_url": row["image_url"] or "",
        "normal_price": int(row["normal_price"]),
        "voucher_code": row["voucher_code"] or "",
        "price_paid": int(row["price_paid"]),
        "best_before": _format_date_iso(row.get("best_before")),
        "expires_at": _format_datetime_iso(row["expires_at"]),
        "status": _map_voucher_status(row["status"]),
        "claimed_at": _format_datetime_iso(row["claimed_at"]),
        "used_at": used_at,
    }


def _row_to_voucher(row: dict[str, Any]) -> VoucherResponse:
    """Convert a database row to VoucherResponse."""
    return VoucherResponse(**_row_to_voucher_dict(row))
