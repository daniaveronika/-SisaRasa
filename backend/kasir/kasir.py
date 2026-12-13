
from fastapi import APIRouter, Depends, HTTPException

from pengguna.database import get_connection
from .auth import require_kasir


router = APIRouter(tags=["Kasir"])


@router.get("/tenants")
def get_tenants(user=Depends(require_kasir)):
    conn = get_connection()

    try:
        rows = conn.execute("""
            SELECT id, code, name,
                   description, address, open_hours
            FROM tenants
            ORDER BY id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


@router.get("/tenants/{tenant_id}/products")
def get_products(
    tenant_id: int,
    user=Depends(require_kasir)
):
    conn = get_connection()

    try:
        tenant = conn.execute(
            "SELECT id FROM tenants WHERE id = ?",
            (tenant_id,)
        ).fetchone()

        if tenant is None:
            raise HTTPException(
                404, "Tenant tidak ditemukan."
            )

        rows = conn.execute("""
            SELECT id,
                   tenant_id AS tenantId,
                   name,
                   category,
                   description,
                   price,
                   image_url AS image
            FROM products
            WHERE tenant_id = ?
            ORDER BY id
        """, (tenant_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()
