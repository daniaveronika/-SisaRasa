
from fastapi import Depends, HTTPException, status

from backend.auth import get_current_user
from backend.database import get_connection


SELLER_ROLES = {"tenant", "seller", "penjual"}


def require_penjual(
    current_user: dict = Depends(get_current_user),
) -> dict:
    role = str(current_user.get("role", "")).strip().lower()

    if role not in SELLER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses khusus akun Penjual.",
        )

    return current_user


def get_seller_scope(user: dict) -> int:
    user_id = user.get("id")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identitas pengguna tidak valid.",
        )

    with get_connection() as conn:
        memberships = conn.execute(
            """
            SELECT
                tm.tenant_id,
                t.name AS tenant_name
            FROM tenant_memberships tm
            JOIN tenants t ON t.id = tm.tenant_id
            WHERE tm.user_id = %s
            ORDER BY tm.tenant_id
            """,
            (user_id,),
        ).fetchall()

    if not memberships:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Akun Penjual belum terhubung dengan tenant. "
                "Periksa tenant_memberships."
            ),
        )

    if len(memberships) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Akun Penjual terhubung ke lebih dari satu tenant. "
                "Pemetaan tenant perlu ditentukan terlebih dahulu."
            ),
        )

    return int(memberships[0]["tenant_id"])
