"""
SisaRasa Analytics - Seller Backend.

Modul Penjual menggunakan FastAPI dan autentikasi
yang sama dengan backend Kasir dan Pengguna.
"""

from .router import router

__all__ = ["router"]