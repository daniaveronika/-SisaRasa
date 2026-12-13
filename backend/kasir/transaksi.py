
from fastapi import APIRouter, Depends, HTTPException

from .auth import require_kasir
from .schemas import CheckoutRequest


router = APIRouter(tags=["Transaksi Kasir"])


@router.get("/transactions")
def get_transactions(user=Depends(require_kasir)):
    raise HTTPException(
        status_code=501,
        detail="Skema transaksi Kasir belum terintegrasi."
    )


@router.post("/transactions")
def checkout(
    payload: CheckoutRequest,
    user=Depends(require_kasir)
):
    raise HTTPException(
        status_code=501,
        detail=(
            "Checkout belum tersedia sampai tabel "
            "transaksi dan stok bersama siap."
        )
    )
