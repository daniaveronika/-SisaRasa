
from fastapi import Depends, HTTPException, status

from backend.auth import get_current_user


def require_kasir(user: dict = Depends(get_current_user)) -> dict:
    """Validate that the authenticated user has the global cashier role."""
    if user.get("role") != "cashier":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses khusus kasir.",
        )

    return user
