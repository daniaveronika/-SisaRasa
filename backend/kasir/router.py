
from fastapi import APIRouter

from .kasir import router as kasir_router
from .dashboard import router as dashboard_router
from .transaksi import router as transaksi_router
from .voucher import router as voucher_router


router = APIRouter(prefix="/api/cashier")

router.include_router(kasir_router)
router.include_router(dashboard_router)
router.include_router(transaksi_router)
router.include_router(voucher_router)
