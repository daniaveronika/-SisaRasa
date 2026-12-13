
from fastapi import Depends, HTTPException
from pengguna.auth import get_current_user
from pengguna.database import get_connection


def require_kasir(user=Depends(get_current_user)):
    conn = get_connection()

    try:
        account = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user["id"],)
        ).fetchone()

        if account is None:
            raise HTTPException(401, "Akun tidak ditemukan.")

        account = dict(account)

        if account.get("role") != "cashier":
            raise HTTPException(403, "Akses khusus kasir.")

        return user

    finally:
        conn.close()
