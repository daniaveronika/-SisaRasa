
import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

# Ambil .env dari folder utama project
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT_DIR, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL belum ditemukan di file .env")


@contextmanager
def get_connection():
    conn = psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row
    )

    try:
        yield conn
    finally:
        conn.close()

if __name__ == "__main__":
    with get_connection() as conn:
        print("Koneksi PostgreSQL berhasil!")
        print("Database:", conn.info.dbname)