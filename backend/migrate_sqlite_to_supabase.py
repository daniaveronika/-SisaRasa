"""Read-only SQLite to Supabase PostgreSQL migration script for SisaRasa.

Default execution runs in DRY RUN mode (no writes to PostgreSQL).
Pass --execute to perform the migration inside a single PostgreSQL transaction.
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE_PATH = Path(r"F:\SEMESTER 5\ISIT\SISARASA\backend\sisarasa.db")
WIB_TZ = timezone(timedelta(hours=7))
TARGET_TABLES = ("tenants", "products", "flash_sales")
DUMMY_PRODUCT_STOCK = 20


def _sanitize_message(msg: str, secret_values: list[str] | None = None) -> str:
    """Redact connection URIs and sensitive values from error output."""
    sanitized = re.sub(
        r"postgres(?:ql)?://[^\s'\"`]+",
        "postgresql://[REDACTED]",
        msg,
        flags=re.IGNORECASE,
    )
    for val in secret_values or []:
        if val:
            sanitized = sanitized.replace(val, "[REDACTED]")
    return sanitized


def _parse_wib_datetime(value: str) -> datetime:
    """Parse an ISO timestamp string and normalize it to WIB (+07:00)."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=WIB_TZ)
    return dt.astimezone(WIB_TZ)


def load_sqlite_data(sqlite_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Read and transform tenants, products, and flash_sales from SQLite (read-only)."""
    if not sqlite_path.is_file():
        raise FileNotFoundError(f"Database SQLite sumber tidak ditemukan: {sqlite_path}")

    uri = f"{sqlite_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row

    try:
        orphan_products = conn.execute(
            """
            SELECT p.id, p.tenant_id
            FROM products p
            LEFT JOIN tenants t ON t.id = p.tenant_id
            WHERE t.id IS NULL
            """
        ).fetchall()
        if orphan_products:
            ids = [r["id"] for r in orphan_products]
            raise ValueError(f"Produk memiliki tenant_id tidak valid di SQLite: {ids}")

        orphan_flash_sales = conn.execute(
            """
            SELECT fs.id, fs.product_id
            FROM flash_sales fs
            LEFT JOIN products p ON p.id = fs.product_id
            WHERE p.id IS NULL
            """
        ).fetchall()
        if orphan_flash_sales:
            ids = [r["id"] for r in orphan_flash_sales]
            raise ValueError(f"Flash sale memiliki product_id tidak valid di SQLite: {ids}")

        raw_tenants = conn.execute(
            """
            SELECT id, code, name, description, address, open_hours
            FROM tenants
            ORDER BY id ASC
            """
        ).fetchall()

        raw_products = conn.execute(
            """
            SELECT id, tenant_id, name, category, description, price, image_url, is_featured
            FROM products
            ORDER BY id ASC
            """
        ).fetchall()

        raw_flash_sales = conn.execute(
            """
            SELECT
                fs.id,
                fs.product_id,
                p.tenant_id,
                fs.discount_price,
                fs.initial_stock,
                fs.stock,
                fs.expires_at,
                fs.is_active,
                fs.created_at
            FROM flash_sales fs
            JOIN products p ON p.id = fs.product_id
            ORDER BY fs.id ASC
            """
        ).fetchall()
    finally:
        conn.close()

    tenants = [
        {
            "id": int(r["id"]),
            "code": r["code"],
            "name": r["name"],
            "description": r["description"],
            "address": r["address"],
            "open_hours": r["open_hours"],
        }
        for r in raw_tenants
    ]

    products = [
        {
            "id": int(r["id"]),
            "tenant_id": int(r["tenant_id"]),
            "name": r["name"],
            "category": r["category"],
            "description": r["description"],
            "price": int(r["price"]),
            "stock": DUMMY_PRODUCT_STOCK,
            "image_url": r["image_url"],
            "is_available": True,
            "is_featured": bool(r["is_featured"]),
        }
        for r in raw_products
    ]

    flash_sales = []
    for r in raw_flash_sales:
        starts_at = _parse_wib_datetime(r["created_at"])
        ends_at = _parse_wib_datetime(r["expires_at"])
        flash_sales.append(
            {
                "id": int(r["id"]),
                "product_id": int(r["product_id"]),
                "tenant_id": int(r["tenant_id"]),
                "discount_price": int(r["discount_price"]),
                "initial_stock": int(r["initial_stock"]),
                "remaining_stock": int(r["stock"]),
                "best_before": ends_at.date(),
                "starts_at": starts_at,
                "ends_at": ends_at,
                "is_active": bool(r["is_active"]),
            }
        )

    return {
        "tenants": tenants,
        "products": products,
        "flash_sales": flash_sales,
    }


def _check_target_tables_empty(conn: psycopg.Connection) -> None:
    """Abort if any target table in Supabase already contains rows."""
    non_empty: list[str] = []
    for table in TARGET_TABLES:
        row = conn.execute(f"SELECT COUNT(*) AS total FROM {table}").fetchone()
        count = int(row["total"])
        if count > 0:
            non_empty.append(f"{table} ({count} baris)")

    if non_empty:
        raise RuntimeError(
            "Migrasi dibatalkan karena tabel tujuan di Supabase tidak kosong: "
            + ", ".join(non_empty)
        )


def _uses_always_identity(conn: psycopg.Connection, table_name: str) -> bool:
    """Return True if table.id is defined as GENERATED ALWAYS AS IDENTITY."""
    row = conn.execute(
        """
        SELECT identity_generation
        FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = %s
          AND column_name = 'id'
        """,
        (table_name,),
    ).fetchone()
    return bool(row and row["identity_generation"] == "ALWAYS")


def _insert_rows(
    conn: psycopg.Connection,
    table_name: str,
    columns: tuple[str, ...],
    rows: list[dict[str, Any]],
) -> None:
    """Insert rows into table_name, preserving explicit id values."""
    if not rows:
        return

    override_clause = (
        " OVERRIDING SYSTEM VALUE" if _uses_always_identity(conn, table_name) else ""
    )
    cols_sql = ", ".join(columns)
    vals_sql = ", ".join(f"%({col})s" for col in columns)
    sql = f"INSERT INTO {table_name} ({cols_sql}){override_clause} VALUES ({vals_sql})"

    with conn.cursor() as cur:
        cur.executemany(sql, rows)


def _reset_identity_sequences(conn: psycopg.Connection) -> dict[str, int]:
    """Reset id sequences for all migrated tables to MAX(id)."""
    sequence_values: dict[str, int] = {}
    for table in TARGET_TABLES:
        seq_row = conn.execute(
            "SELECT pg_get_serial_sequence(%s, 'id') AS seq_name",
            (table,),
        ).fetchone()
        seq_name = seq_row["seq_name"] if seq_row else None
        if not seq_name:
            raise RuntimeError(f"Sequence untuk {table}.id tidak ditemukan.")

        max_row = conn.execute(f"SELECT COALESCE(MAX(id), 0) AS max_id FROM {table}").fetchone()
        max_id = int(max_row["max_id"])
        if max_id > 0:
            conn.execute("SELECT setval(%s, %s, TRUE)", (seq_name, max_id))
            sequence_values[table] = max_id
        else:
            conn.execute("SELECT setval(%s, 1, FALSE)", (seq_name,))
            sequence_values[table] = 0

    return sequence_values


def _validate_migrated_data(
    conn: psycopg.Connection,
    expected_counts: dict[str, int],
) -> None:
    """Verify row counts and foreign key integrity inside the transaction."""
    for table, expected in expected_counts.items():
        actual = int(conn.execute(f"SELECT COUNT(*) AS total FROM {table}").fetchone()["total"])
        if actual != expected:
            raise RuntimeError(
                f"Validasi jumlah data {table} gagal: target={actual}, sumber={expected}"
            )

    orphan_products = int(
        conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM products p
            LEFT JOIN tenants t ON t.id = p.tenant_id
            WHERE t.id IS NULL
            """
        ).fetchone()["total"]
    )
    if orphan_products > 0:
        raise RuntimeError(f"Validasi FK gagal: {orphan_products} produk tanpa tenant valid.")

    orphan_fs_product = int(
        conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM flash_sales fs
            LEFT JOIN products p ON p.id = fs.product_id
            WHERE p.id IS NULL
            """
        ).fetchone()["total"]
    )
    if orphan_fs_product > 0:
        raise RuntimeError(
            f"Validasi FK gagal: {orphan_fs_product} flash_sales tanpa product_id valid."
        )

    orphan_fs_tenant = int(
        conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM flash_sales fs
            LEFT JOIN tenants t ON t.id = fs.tenant_id
            WHERE t.id IS NULL
            """
        ).fetchone()["total"]
    )
    if orphan_fs_tenant > 0:
        raise RuntimeError(
            f"Validasi FK gagal: {orphan_fs_tenant} flash_sales tanpa tenant_id valid."
        )

    mismatched_fs_tenant = int(
        conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM flash_sales fs
            JOIN products p ON p.id = fs.product_id
            WHERE fs.tenant_id <> p.tenant_id
            """
        ).fetchone()["total"]
    )
    if mismatched_fs_tenant > 0:
        raise RuntimeError(
            f"Validasi relasi gagal: {mismatched_fs_tenant} flash_sales memiliki tenant_id tidak sesuai produk."
        )


def _print_preview(data: dict[str, list[dict[str, Any]]]) -> None:
    """Print non-sensitive summary and sample transformed records."""
    print("=== Ringkasan Data Sumber SQLite ===")
    for table in TARGET_TABLES:
        print(f"- {table}: {len(data[table])} baris")

    if data["flash_sales"]:
        sample_fs = data["flash_sales"][0]
        print(
            "Contoh transformasi flash_sales[0]: "
            f"id={sample_fs['id']}, product_id={sample_fs['product_id']}, "
            f"tenant_id={sample_fs['tenant_id']}, remaining_stock={sample_fs['remaining_stock']}, "
            f"best_before={sample_fs['best_before'].isoformat()}, "
            f"starts_at={sample_fs['starts_at'].isoformat()}, "
            f"ends_at={sample_fs['ends_at'].isoformat()}, "
            f"is_active={sample_fs['is_active']}"
        )


def run_migration(sqlite_path: Path, execute: bool) -> int:
    """Execute DRY RUN or full transactional migration."""
    load_dotenv(ROOT_DIR / ".env")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("Error: DATABASE_URL belum ditemukan di file .env workspace aktif.", file=sys.stderr)
        return 1

    mode_label = "EXECUTE" if execute else "DRY RUN"
    print(f"Mode: {mode_label}")
    print(f"Sumber SQLite (read-only): {sqlite_path}")

    data = load_sqlite_data(sqlite_path)
    _print_preview(data)

    try:
        with psycopg.connect(database_url, row_factory=dict_row, connect_timeout=15) as conn:
            if not execute:
                _check_target_tables_empty(conn)
                conn.rollback()
                print(
                    "[DRY RUN] Pengecekan koneksi, kekosongan tabel Supabase, dan transformasi data berhasil. "
                    "Tidak ada data yang ditulis."
                )
                return 0

            with conn.transaction():
                _check_target_tables_empty(conn)

                _insert_rows(
                    conn,
                    "tenants",
                    ("id", "code", "name", "description", "address", "open_hours"),
                    data["tenants"],
                )
                _insert_rows(
                    conn,
                    "products",
                    (
                        "id",
                        "tenant_id",
                        "name",
                        "category",
                        "description",
                        "price",
                        "stock",
                        "image_url",
                        "is_available",
                        "is_featured",
                    ),
                    data["products"],
                )
                _insert_rows(
                    conn,
                    "flash_sales",
                    (
                        "id",
                        "product_id",
                        "tenant_id",
                        "discount_price",
                        "initial_stock",
                        "remaining_stock",
                        "best_before",
                        "starts_at",
                        "ends_at",
                        "is_active",
                    ),
                    data["flash_sales"],
                )

                expected_counts = {table: len(data[table]) for table in TARGET_TABLES}
                _validate_migrated_data(conn, expected_counts)
                seq_values = _reset_identity_sequences(conn)

            print("[EXECUTE] Migrasi berhasil di-commit dalam satu transaksi.")
            print(f"Sequence di-reset ke MAX(id): {seq_values}")
            return 0

    except Exception as exc:
        safe_msg = _sanitize_message(str(exc), [database_url])
        print(f"Migrasi dibatalkan ({type(exc).__name__}): {safe_msg}", file=sys.stderr)
        return 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrasi read-only SQLite (tenants, products, flash_sales) ke Supabase PostgreSQL."
    )
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=DEFAULT_SQLITE_PATH,
        help="Path file SQLite sumber (default: F:\\SEMESTER 5\\ISIT\\SISARASA\\backend\\sisarasa.db).",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Jalankan migrasi sebenarnya ke Supabase (tanpa flag ini, berjalan dalam mode DRY RUN).",
    )
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args()
    return run_migration(sqlite_path=args.sqlite_path, execute=args.execute)


if __name__ == "__main__":
    raise SystemExit(main())
