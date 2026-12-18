import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    print("GAGAL: DATABASE_URL tidak ditemukan di .env")
else:
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=10) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT current_database(), current_user;")
                result = cursor.fetchone()

        print("KONEKSI BERHASIL!")
        print("Database:", result[0])
        print("User:", result[1])

    except Exception as e:
        print("KONEKSI GAGAL!")
        print("Error:", e)