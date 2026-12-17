
from fastapi import APIRouter, Depends, HTTPException, status

from backend.database import get_connection
from backend.voucher_utils import (
    _USER_VOUCHER_FROM_SQL,
    _USER_VOUCHER_SELECT_SQL,
    _row_to_voucher_dict,
    _sync_expired_vouchers,
)
from .auth import require_kasir
from .dashboard import router as dashboard_router
from .kasir import router as kasir_router
from .schemas import CashierRedeemVoucherRequest, CashierRedeemVoucherResponse
from .transaksi import router as transaksi_router
from .voucher import router as voucher_router


router = APIRouter(prefix="/api/cashier")

router.include_router(kasir_router)
router.include_router(dashboard_router)
router.include_router(transaksi_router)
router.include_router(voucher_router)


@router.post("/vouchers/redeem", response_model=CashierRedeemVoucherResponse)
def cashier_redeem_voucher(
    payload: CashierRedeemVoucherRequest,
    current_user: dict = Depends(require_kasir),
):
    """Redeem an active customer flash sale voucher as a global cashier."""
    voucher_code = payload.voucher_code

    with get_connection() as conn:
        _sync_expired_vouchers(conn)
        with conn.transaction():
            locked = conn.execute(
                """
                SELECT
                    id,
                    status,
                    (expires_at < NOW()) AS is_expired
                FROM user_vouchers
                WHERE UPPER(voucher_code) = %s
                FOR UPDATE
                """,
                (voucher_code,),
            ).fetchone()

            if not locked:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Voucher tidak ditemukan.",
                )

            if locked["status"] == "redeemed":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Voucher ini sudah digunakan sebelumnya dan tidak dapat digunakan kembali.",
                )

            if locked["status"] == "cancelled":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Voucher ini telah dibatalkan dan tidak dapat ditukarkan.",
                )

            if locked["status"] == "expired" or locked["is_expired"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Voucher ini telah kedaluwarsa dan tidak dapat ditukarkan.",
                )

            if locked["status"] != "active":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Status voucher tidak valid untuk ditukarkan.",
                )

            updated = conn.execute(
                """
                UPDATE user_vouchers
                SET status = 'redeemed',
                    redeemed_at = NOW(),
                    redeemed_by = %s
                WHERE id = %s
                  AND status = 'active'
                  AND expires_at >= NOW()
                RETURNING id
                """,
                (current_user["id"], locked["id"]),
            ).fetchone()

            if not updated:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Voucher tidak dapat ditukarkan karena status berubah.",
                )

            row = conn.execute(
                f"""
                SELECT
                    {_USER_VOUCHER_SELECT_SQL},
                    uv.redeemed_by,
                    u.name AS user_name,
                    u.email AS user_email,
                    u.phone AS user_phone
                {_USER_VOUCHER_FROM_SQL}
                WHERE uv.id = %s
                """,
                (updated["id"],),
            ).fetchone()

    base_data = _row_to_voucher_dict(row)
    return CashierRedeemVoucherResponse(
        **base_data,
        redeemed_by=int(row["redeemed_by"]) if row["redeemed_by"] is not None else None,
        redeemed_at=base_data["used_at"],
        user_name=row["user_name"] or "",
        user_email=row["user_email"] or "",
        user_phone=row["user_phone"] or "",
    )
