
from fastapi import APIRouter, Depends, HTTPException

from .auth import require_kasir


router = APIRouter(tags=["Dashboard Kasir"])


@router.get("/dashboard")
def get_dashboard(user=Depends(require_kasir)):
    raise HTTPException(
        status_code=501,
        detail="Statistik transaksi Kasir belum terintegrasi."
    )
