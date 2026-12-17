import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL belum ditemukan di file .env")

try:
    with psycopg.connect(DATABASE_URL, connect_timeout=10) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user;")
            result = cur.fetchone()

    print("Koneksi Supabase berhasil!")
    print(f"Database: {result[0]}")
    print(f"User: {result[1]}")

except Exception as e:
    print("Koneksi Supabase gagal.")
    print(f"Detail: {e}")
