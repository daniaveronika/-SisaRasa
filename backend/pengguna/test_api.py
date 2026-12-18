"""Rollback-safe ASGI integration tests for SisaRasa Customer API (Supabase PostgreSQL).

Runs against the FastAPI ASGI app in-process using an isolated PostgreSQL
transaction that is always rolled back after each test so Supabase data and
stock remain untouched.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from typing import Any

from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row
import pytest

import backend.auth as auth_mod
import backend.kasir.dashboard as kasir_dash_mod
import backend.kasir.kasir as kasir_mod
import backend.kasir.router as kasir_router_mod
import backend.voucher_utils as voucher_utils_mod
from backend.pengguna import main as main_mod

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(ROOT_DIR, ".env"))


def _asgi_raw_request(
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    token: str | None = None,
) -> tuple[int, dict[str, str], bytes]:
    """Execute an HTTP request against the FastAPI ASGI app and return status, headers, raw body."""
    raw_path, _, query_str = path.partition("?")
    payload_bytes = json.dumps(body).encode("utf-8") if body is not None else b""

    headers: list[tuple[bytes, bytes]] = [(b"host", b"testserver")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(payload_bytes)).encode("ascii")))
    if token:
        headers.append((b"authorization", f"Bearer {token}".encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": raw_path,
        "raw_path": raw_path.encode("ascii"),
        "query_string": query_str.encode("ascii"),
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }

    sent_body = False
    done_event = asyncio.Event()
    response_status = 500
    response_headers: dict[str, str] = {}
    response_chunks: list[bytes] = []

    async def receive():
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": payload_bytes, "more_body": False}
        await done_event.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal response_status
        if message["type"] == "http.response.start":
            response_status = message["status"]
            for k, v in message.get("headers", []):
                response_headers[k.decode("latin1").lower()] = v.decode("latin1")
        elif message["type"] == "http.response.body":
            response_chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                done_event.set()

    async def _call():
        try:
            await main_mod.app(scope, receive, send)
        finally:
            done_event.set()

    asyncio.run(_call())
    return response_status, response_headers, b"".join(response_chunks)


def _asgi_request(
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    token: str | None = None,
) -> tuple[int, Any]:
    """Execute an HTTP request against the FastAPI ASGI app without httpx."""
    response_status, _, raw_bytes = _asgi_raw_request(method, path, body=body, token=token)
    raw_resp = raw_bytes.decode("utf-8")
    parsed = json.loads(raw_resp) if raw_resp else None
    return response_status, parsed


def _get_table_counts(conn: psycopg.Connection) -> dict[str, int]:
    tables = (
        "tenants",
        "products",
        "flash_sales",
        "transactions",
        "transaction_items",
        "user_vouchers",
        "users",
    )
    return {
        tbl: int(conn.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}").fetchone()["cnt"])
        for tbl in tables
    }


@pytest.fixture(scope="module")
def db_module_conn():
    """Open one PostgreSQL connection for the test module and roll back at teardown."""
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        pytest.skip("DATABASE_URL belum tersedia.")

    with psycopg.connect(db_url, row_factory=dict_row, connect_timeout=10) as conn:
        conn.execute("BEGIN")

        @contextmanager
        def _shared_get_connection():
            yield conn

        orig_main_conn = main_mod.get_connection
        orig_auth_conn = auth_mod.get_connection
        orig_kasir_conn = kasir_router_mod.get_connection
        orig_kasir_mod_conn = kasir_mod.get_connection
        orig_kasir_dash_conn = kasir_dash_mod.get_connection
        orig_utils_conn = voucher_utils_mod.get_connection
        main_mod.get_connection = _shared_get_connection
        auth_mod.get_connection = _shared_get_connection
        kasir_router_mod.get_connection = _shared_get_connection
        kasir_mod.get_connection = _shared_get_connection
        kasir_dash_mod.get_connection = _shared_get_connection
        voucher_utils_mod.get_connection = _shared_get_connection

        try:
            yield conn
        finally:
            main_mod.get_connection = orig_main_conn
            auth_mod.get_connection = orig_auth_conn
            kasir_router_mod.get_connection = orig_kasir_conn
            kasir_mod.get_connection = orig_kasir_mod_conn
            kasir_dash_mod.get_connection = orig_kasir_dash_conn
            voucher_utils_mod.get_connection = orig_utils_conn
            conn.rollback()


@pytest.fixture()
def db_ctx(db_module_conn: psycopg.Connection):
    """Wrap each test in a SAVEPOINT that is always rolled back after the test."""
    conn = db_module_conn
    conn.execute("SAVEPOINT sp_test_case")

    try:
        u1_id = conn.execute(
            """
            INSERT INTO users (role_id, name, email, password_hash, phone)
            VALUES (1, 'Uji Satu', 'uji_satu@example.test', 'unused$hash', '08110001')
            RETURNING id
            """
        ).fetchone()["id"]
        u2_id = conn.execute(
            """
            INSERT INTO users (role_id, name, email, password_hash, phone)
            VALUES (1, 'Uji Dua', 'uji_dua@example.test', 'unused$hash', '08110002')
            RETURNING id
            """
        ).fetchone()["id"]
        cashier_id = conn.execute(
            """
            INSERT INTO users (role_id, name, email, password_hash, phone)
            VALUES (2, 'Uji Kasir', 'uji_kasir@example.test', 'unused$hash', '08110003')
            RETURNING id
            """
        ).fetchone()["id"]
        seller_id = conn.execute(
            """
            INSERT INTO users (role_id, name, email, password_hash, phone)
            VALUES (3, 'Uji Seller', 'uji_seller@example.test', 'unused$hash', '08110004')
            RETURNING id
            """
        ).fetchone()["id"]

        tenant_id = conn.execute(
            """
            INSERT INTO tenants (code, name, description, address, open_hours)
            VALUES ('UJI9', 'Tenant Uji', 'Tenant fixture', 'Jl. Uji No. 9', '08.00 - 21.00 WIB')
            RETURNING id
            """
        ).fetchone()["id"]

        product_id = conn.execute(
            """
            INSERT INTO products (
                tenant_id, name, category, description, price, stock,
                image_url, is_available, is_featured
            )
            VALUES (%s, 'Menu Uji', 'Makanan', 'Deskripsi uji', 30000, 5, '/images/test.jpg', TRUE, TRUE)
            RETURNING id
            """,
            (tenant_id,),
        ).fetchone()["id"]

        now_wib = datetime.now(main_mod.WIB_TIMEZONE)
        bb_date = (now_wib + timedelta(days=2)).date()
        fs_id = conn.execute(
            """
            INSERT INTO flash_sales (
                product_id, tenant_id, discount_price, initial_stock, remaining_stock,
                best_before, starts_at, ends_at, is_active
            )
            VALUES (%s, %s, 15000, 5, 5, %s, NOW() - INTERVAL '1 hour', NOW() + INTERVAL '1 day', TRUE)
            RETURNING id
            """,
            (product_id, tenant_id, bb_date),
        ).fetchone()["id"]

        yield {
            "conn": conn,
            "u1_id": int(u1_id),
            "u2_id": int(u2_id),
            "cashier_id": int(cashier_id),
            "seller_id": int(seller_id),
            "u1_token": auth_mod.create_access_token(int(u1_id), "uji_satu@example.test"),
            "u2_token": auth_mod.create_access_token(int(u2_id), "uji_dua@example.test"),
            "cashier_token": auth_mod.create_access_token(int(cashier_id), "uji_kasir@example.test"),
            "seller_token": auth_mod.create_access_token(int(seller_id), "uji_seller@example.test"),
            "tenant_id": int(tenant_id),
            "product_id": int(product_id),
            "fs_id": int(fs_id),
            "bb_date": bb_date,
        }
    finally:
        conn.execute("ROLLBACK TO SAVEPOINT sp_test_case")
        conn.execute("RELEASE SAVEPOINT sp_test_case")


def test_health_products_and_flash_sales_read_endpoints(db_ctx):
    code, health = _asgi_request("GET", "/api/health")
    assert code == 200 and health["status"] == "ok"

    code, prod_list = _asgi_request("GET", "/api/products?search=Menu%20Uji")
    assert code == 200 and prod_list["total"] == 1
    assert prod_list["items"][0]["id"] == db_ctx["product_id"]
    assert prod_list["items"][0]["flash_sale_id"] == db_ctx["fs_id"]

    code, prod_detail = _asgi_request("GET", f"/api/products/{db_ctx['product_id']}")
    assert code == 200 and prod_detail["name"] == "Menu Uji"

    code, fs_list = _asgi_request("GET", "/api/flash-sales?category=Makanan&search=Menu%20Uji")
    assert code == 200 and fs_list["total"] == 1
    assert fs_list["items"][0]["id"] == db_ctx["fs_id"]
    assert fs_list["items"][0]["stock"] == 5

    code, fs_detail = _asgi_request("GET", f"/api/flash-sales/{db_ctx['fs_id']}")
    assert code == 200 and fs_detail["normal_price"] == 30000


def test_claim_creates_pending_transaction_and_reuses_same_pending(db_ctx):
    conn = db_ctx["conn"]
    code, order = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201, order
    assert order["payment_status"] == "pending"
    assert order["status"] == "pending"
    assert order["total_amount"] == 15000
    assert "voucher_code" not in order

    tx = conn.execute(
        "SELECT * FROM transactions WHERE id = %s", (order["transaction_id"],)
    ).fetchone()
    assert tx["transaction_type"] == "voucher_purchase"
    assert tx["payment_status"] == "pending"
    assert tx["status"] == "pending"
    assert tx["paid_at"] is None

    items = conn.execute(
        "SELECT * FROM transaction_items WHERE transaction_id = %s", (order["transaction_id"],)
    ).fetchall()
    assert len(items) == 1
    assert int(items[0]["unit_price"]) == 15000
    assert int(items[0]["subtotal"]) == 15000
    assert items[0]["quantity"] == 1

    vouchers = conn.execute(
        "SELECT * FROM user_vouchers WHERE purchase_transaction_id = %s",
        (order["transaction_id"],),
    ).fetchall()
    assert len(vouchers) == 0

    p_stock = conn.execute(
        "SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)
    ).fetchone()["stock"]
    fs_stock = conn.execute(
        "SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)
    ).fetchone()["remaining_stock"]
    assert p_stock == 5 and fs_stock == 5

    # Re-claiming while pending reuses existing pending transaction with HTTP 200
    code2, reused = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code2 == 200, reused
    assert reused["transaction_id"] == order["transaction_id"]
    tx_count = conn.execute(
        "SELECT COUNT(*) AS cnt FROM transactions WHERE user_id = %s", (db_ctx["u1_id"],)
    ).fetchone()["cnt"]
    assert tx_count == 1


def test_pay_success_decrements_stocks_issues_voucher_and_is_idempotent(db_ctx):
    conn = db_ctx["conn"]
    code, order = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201

    # Change flash sale price after pending created & send tampered client fields:
    # backend must still charge transaction_items.unit_price (15000) and ignore client price
    conn.execute("UPDATE flash_sales SET discount_price = 21000 WHERE id = %s", (db_ctx["fs_id"],))

    code, paid = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {
            "outcome": "paid",
            "payment_method": "qris",
            "price": 1,
            "product_id": 99999,
            "quantity": 99,
        },
        token=db_ctx["u1_token"],
    )
    assert code == 200, paid
    assert paid["payment_status"] == "paid"
    assert paid["status"] == "completed"
    assert paid["payment_method"] == "qris"
    assert paid["paid_at"] is not None
    assert paid["voucher"] is not None
    assert paid["voucher"]["voucher_code"].startswith("SR-")
    assert paid["voucher"]["price_paid"] == 15000
    assert paid["voucher"]["status"] == "Aktif"
    assert paid["voucher"]["expires_at"] == f"{db_ctx['bb_date'].isoformat()}T23:59:59+07:00"

    p_stock = conn.execute(
        "SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)
    ).fetchone()["stock"]
    fs_stock = conn.execute(
        "SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)
    ).fetchone()["remaining_stock"]
    assert p_stock == 4 and fs_stock == 4

    uv_rows = conn.execute(
        "SELECT * FROM user_vouchers WHERE purchase_transaction_id = %s",
        (order["transaction_id"],),
    ).fetchall()
    assert len(uv_rows) == 1

    # Verify GET vouchers and impact stats reflect the issued voucher
    code, list_v = _asgi_request("GET", "/api/vouchers", token=db_ctx["u1_token"])
    assert code == 200 and list_v["total"] == 1
    assert list_v["items"][0]["voucher_code"] == paid["voucher"]["voucher_code"]

    code, impact = _asgi_request("GET", "/api/stats/impact", token=db_ctx["u1_token"])
    assert code == 200 and impact["active_count"] == 1 and impact["saved_money"] == 15000

    # Repeating paid request must be idempotent
    code, retry = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {"outcome": "paid", "payment_method": "online"},
        token=db_ctx["u1_token"],
    )
    assert code == 200
    assert retry["voucher"]["voucher_code"] == paid["voucher"]["voucher_code"]
    p_stock_after = conn.execute(
        "SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)
    ).fetchone()["stock"]
    fs_stock_after = conn.execute(
        "SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)
    ).fetchone()["remaining_stock"]
    uv_count_after = conn.execute(
        "SELECT COUNT(*) AS cnt FROM user_vouchers WHERE purchase_transaction_id = %s",
        (order["transaction_id"],),
    ).fetchone()["cnt"]
    assert p_stock_after == 4 and fs_stock_after == 4 and uv_count_after == 1


def test_pay_null_best_before_uses_ends_at_wib_end_of_day(db_ctx):
    conn = db_ctx["conn"]
    # 2026-12-20 18:30:00 UTC == 2026-12-21 01:30:00 WIB -> expires 2026-12-21T23:59:59+07:00
    ends_utc = datetime(2026, 12, 20, 18, 30, 0, tzinfo=timezone.utc)
    fs_null_id = conn.execute(
        """
        INSERT INTO flash_sales (
            product_id, tenant_id, discount_price, initial_stock, remaining_stock,
            best_before, starts_at, ends_at, is_active
        )
        VALUES (%s, %s, 14000, 3, 3, NULL, NOW() - INTERVAL '1 hour', %s, TRUE)
        RETURNING id
        """,
        (db_ctx["product_id"], db_ctx["tenant_id"], ends_utc),
    ).fetchone()["id"]

    code, order = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": int(fs_null_id)},
        token=db_ctx["u1_token"],
    )
    assert code == 201

    code, paid = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {"outcome": "paid", "payment_method": "online"},
        token=db_ctx["u1_token"],
    )
    assert code == 200, paid
    assert paid["voucher"]["best_before"] == ""
    assert paid["voucher"]["expires_at"] == "2026-12-21T23:59:59+07:00"


def test_pay_failed_cancels_transaction_and_blocks_subsequent_paid(db_ctx):
    conn = db_ctx["conn"]
    code, order = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201

    code, failed = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {"outcome": "failed", "payment_method": "online"},
        token=db_ctx["u1_token"],
    )
    assert code == 200, failed
    assert failed["payment_status"] == "failed"
    assert failed["status"] == "cancelled"
    assert failed["paid_at"] is None
    assert failed["voucher"] is None

    p_stock = conn.execute(
        "SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)
    ).fetchone()["stock"]
    fs_stock = conn.execute(
        "SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)
    ).fetchone()["remaining_stock"]
    uv_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM user_vouchers WHERE purchase_transaction_id = %s",
        (order["transaction_id"],),
    ).fetchone()["cnt"]
    assert p_stock == 5 and fs_stock == 5 and uv_cnt == 0

    # Repeat failed is idempotent
    code, retry_fail = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {"outcome": "failed", "payment_method": "qris"},
        token=db_ctx["u1_token"],
    )
    assert code == 200 and retry_fail["payment_status"] == "failed" and retry_fail["voucher"] is None

    # Attempting paid after failed must return 409
    code, pay_after_fail = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {"outcome": "paid", "payment_method": "online"},
        token=db_ctx["u1_token"],
    )
    assert code == 409, pay_after_fail

    # User may start a fresh claim after previous failure
    code, new_order = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201 and new_order["transaction_id"] != order["transaction_id"]


def test_security_and_ownership_validations(db_ctx):
    conn = db_ctx["conn"]
    code, order = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201

    # Another user cannot pay u1's transaction
    code, other = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {"outcome": "paid"},
        token=db_ctx["u2_token"],
    )
    assert code == 404

    # Unknown transaction_id returns 404
    code, missing = _asgi_request(
        "POST",
        "/api/vouchers/transactions/9999999/pay",
        {"outcome": "paid"},
        token=db_ctx["u1_token"],
    )
    assert code == 404

    # Non-voucher_purchase (pos_sale) transaction cannot be paid via this endpoint
    pos_tx_id = conn.execute(
        """
        INSERT INTO transactions (
            transaction_code, user_id, cashier_id, transaction_type,
            total_amount, payment_method, payment_status, status
        )
        VALUES ('TEST-POS-001', %s, %s, 'pos_sale', 30000, 'cash', 'pending', 'pending')
        RETURNING id
        """,
        (db_ctx["u1_id"], db_ctx["cashier_id"]),
    ).fetchone()["id"]
    code, pos_resp = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{int(pos_tx_id)}/pay",
        {"outcome": "paid"},
        token=db_ctx["u1_token"],
    )
    assert code == 404


def test_stock_and_eligibility_failures_during_payment(db_ctx):
    conn = db_ctx["conn"]

    # 1. Insufficient product stock at payment time
    code, ord1 = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201
    conn.execute("UPDATE products SET stock = 0 WHERE id = %s", (db_ctx["product_id"],))
    code, res1 = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{ord1['transaction_id']}/pay",
        {"outcome": "paid"},
        token=db_ctx["u1_token"],
    )
    assert code == 409, res1
    tx1 = conn.execute("SELECT payment_status, status FROM transactions WHERE id = %s", (ord1["transaction_id"],)).fetchone()
    assert tx1["payment_status"] == "failed" and tx1["status"] == "cancelled"
    assert conn.execute("SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)).fetchone()["remaining_stock"] == 5

    # Restore product stock, test insufficient flash_sales.remaining_stock at payment time
    conn.execute("UPDATE products SET stock = 5 WHERE id = %s", (db_ctx["product_id"],))
    code, ord2 = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201
    conn.execute("UPDATE flash_sales SET remaining_stock = 0 WHERE id = %s", (db_ctx["fs_id"],))
    code, res2 = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{ord2['transaction_id']}/pay",
        {"outcome": "paid"},
        token=db_ctx["u1_token"],
    )
    assert code == 409, res2
    assert conn.execute("SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)).fetchone()["stock"] == 5
    assert conn.execute("SELECT COUNT(*) AS cnt FROM user_vouchers WHERE purchase_transaction_id = %s", (ord2["transaction_id"],)).fetchone()["cnt"] == 0

    # Restore flash_sales.remaining_stock, test inactive / expired flash sale at payment time
    conn.execute("UPDATE flash_sales SET remaining_stock = 5 WHERE id = %s", (db_ctx["fs_id"],))
    code, ord3 = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201
    conn.execute(
        "UPDATE flash_sales SET is_active = FALSE, ends_at = NOW() - INTERVAL '1 minute' WHERE id = %s",
        (db_ctx["fs_id"],),
    )
    code, res3 = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{ord3['transaction_id']}/pay",
        {"outcome": "paid"},
        token=db_ctx["u1_token"],
    )
    assert code == 409, res3
    tx3 = conn.execute("SELECT payment_status, status FROM transactions WHERE id = %s", (ord3["transaction_id"],)).fetchone()
    assert tx3["payment_status"] == "failed" and tx3["status"] == "cancelled"


def test_duplicate_active_voucher_blocked_on_claim_and_parallel_pending_pay(db_ctx):
    conn = db_ctx["conn"]
    code, ord1 = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 201

    # Simulate a second pending transaction created earlier for the same user & flash sale
    ord2_id = conn.execute(
        """
        INSERT INTO transactions (
            transaction_code, user_id, cashier_id, transaction_type,
            total_amount, payment_method, payment_status, status
        )
        VALUES ('TX-SR-DUP-PENDING', %s, NULL, 'voucher_purchase', 15000, 'online', 'pending', 'pending')
        RETURNING id
        """,
        (db_ctx["u1_id"],),
    ).fetchone()["id"]
    conn.execute(
        """
        INSERT INTO transaction_items (
            transaction_id, product_id, tenant_id, flash_sale_id,
            product_name, quantity, unit_price, subtotal
        )
        VALUES (%s, %s, %s, %s, 'Menu Uji', 1, 15000, 15000)
        """,
        (int(ord2_id), db_ctx["product_id"], db_ctx["tenant_id"], db_ctx["fs_id"]),
    )

    # First payment succeeds
    code, paid1 = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{ord1['transaction_id']}/pay",
        {"outcome": "paid"},
        token=db_ctx["u1_token"],
    )
    assert code == 200 and paid1["payment_status"] == "paid"

    # New claim for same flash sale blocked with 409
    code, dup_claim = _asgi_request(
        "POST",
        "/api/vouchers/claim",
        {"flash_sale_id": db_ctx["fs_id"]},
        token=db_ctx["u1_token"],
    )
    assert code == 409, dup_claim

    # Paying second pending transaction must also be rejected with 409 without second voucher
    code, dup_pay = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{int(ord2_id)}/pay",
        {"outcome": "paid"},
        token=db_ctx["u1_token"],
    )
    assert code == 409, dup_pay
    active_cnt = conn.execute(
        "SELECT COUNT(*) AS cnt FROM user_vouchers WHERE user_id = %s AND flash_sale_id = %s AND status = 'active'",
        (db_ctx["u1_id"], db_ctx["fs_id"]),
    ).fetchone()["cnt"]
    assert active_cnt == 1


def _issue_paid_voucher(fs_id: int, token: str) -> dict[str, Any]:
    code, order = _asgi_request("POST", "/api/vouchers/claim", {"flash_sale_id": fs_id}, token=token)
    assert code in (200, 201), order
    code, paid = _asgi_request(
        "POST",
        f"/api/vouchers/transactions/{order['transaction_id']}/pay",
        {"outcome": "paid", "payment_method": "online"},
        token=token,
    )
    assert code == 200 and paid["voucher"] is not None, paid
    return paid["voucher"]


def test_cashier_redeem_active_voucher_across_tenants_and_preserve_stock(db_ctx):
    conn = db_ctx["conn"]

    # Voucher on tenant 1
    v1 = _issue_paid_voucher(db_ctx["fs_id"], db_ctx["u1_token"])
    p1_before = conn.execute("SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)).fetchone()["stock"]
    fs1_before = conn.execute("SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)).fetchone()["remaining_stock"]

    # Second tenant, product, flash sale, and voucher
    tenant2_id = conn.execute(
        """
        INSERT INTO tenants (code, name, description, address, open_hours)
        VALUES ('UJI10', 'Tenant Uji Dua', 'Tenant 2', 'Jl. Uji No. 10', '09.00 - 21.00 WIB')
        RETURNING id
        """
    ).fetchone()["id"]
    prod2_id = conn.execute(
        """
        INSERT INTO products (
            tenant_id, name, category, description, price, stock,
            image_url, is_available, is_featured
        )
        VALUES (%s, 'Minuman Uji', 'Minuman', 'Minuman uji', 20000, 6, '/images/test2.jpg', TRUE, FALSE)
        RETURNING id
        """,
        (int(tenant2_id),),
    ).fetchone()["id"]
    fs2_id = conn.execute(
        """
        INSERT INTO flash_sales (
            product_id, tenant_id, discount_price, initial_stock, remaining_stock,
            best_before, starts_at, ends_at, is_active
        )
        VALUES (%s, %s, 10000, 6, 6, %s, NOW() - INTERVAL '1 hour', NOW() + INTERVAL '1 day', TRUE)
        RETURNING id
        """,
        (int(prod2_id), int(tenant2_id), db_ctx["bb_date"]),
    ).fetchone()["id"]
    v2 = _issue_paid_voucher(int(fs2_id), db_ctx["u2_token"])

    # 1-6: Global cashier redeems voucher from tenant 1
    code, res1 = _asgi_request(
        "POST",
        "/api/cashier/vouchers/redeem",
        {"voucher_code": v1["voucher_code"], "redeemed_by": 99999},
        token=db_ctx["cashier_token"],
    )
    assert code == 200, res1
    assert res1["voucher_code"] == v1["voucher_code"]
    assert res1["status"] == "Digunakan"
    assert res1["redeemed_by"] == db_ctx["cashier_id"]
    assert res1["redeemed_at"] is not None and res1["used_at"] == res1["redeemed_at"]
    assert res1["tenant_name"] == "Tenant Uji"
    assert res1["product_name"] == "Menu Uji"
    assert res1["user_name"] == "Uji Satu"

    db_v1 = conn.execute(
        "SELECT status, redeemed_at, redeemed_by FROM user_vouchers WHERE id = %s",
        (v1["id"],),
    ).fetchone()
    assert db_v1["status"] == "redeemed"
    assert db_v1["redeemed_at"] is not None
    assert int(db_v1["redeemed_by"]) == db_ctx["cashier_id"]

    # Stocks must remain untouched by redeem
    assert conn.execute("SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)).fetchone()["stock"] == p1_before
    assert conn.execute("SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)).fetchone()["remaining_stock"] == fs1_before

    # 13: Same global cashier can redeem voucher from different tenant (supporting 'code' alias too)
    code2, res2 = _asgi_request(
        "POST",
        "/api/cashier/vouchers/redeem",
        {"code": v2["voucher_code"].lower()},
        token=db_ctx["cashier_token"],
    )
    assert code2 == 200, res2
    assert res2["tenant_id"] == int(tenant2_id)
    assert res2["status"] == "Digunakan"
    assert res2["redeemed_by"] == db_ctx["cashier_id"]

    # 7 & 15: Second redeem attempt on already redeemed voucher is rejected (409) without altering redeemed_at/redeemed_by
    code_dup, dup_res = _asgi_request(
        "POST",
        "/api/cashier/vouchers/redeem",
        {"voucher_code": v1["voucher_code"]},
        token=db_ctx["cashier_token"],
    )
    assert code_dup == 409, dup_res
    db_v1_after = conn.execute(
        "SELECT status, redeemed_at, redeemed_by FROM user_vouchers WHERE id = %s",
        (v1["id"],),
    ).fetchone()
    assert db_v1_after == db_v1


def test_cashier_redeem_rejects_expired_cancelled_missing_and_unauthorized_roles(db_ctx):
    conn = db_ctx["conn"]
    v_exp = _issue_paid_voucher(db_ctx["fs_id"], db_ctx["u1_token"])
    v_can = _issue_paid_voucher(db_ctx["fs_id"], db_ctx["u2_token"])
    stock_before_expiry = conn.execute(
        """
        SELECT p.stock, fs.remaining_stock
        FROM flash_sales fs
        JOIN products p ON p.id = fs.product_id
        WHERE fs.id = %s
        """,
        (db_ctx["fs_id"],),
    ).fetchone()

    # 11 & 12: Regular user and seller must be rejected (403)
    for tok in (db_ctx["u1_token"], db_ctx["seller_token"]):
        code_role, _ = _asgi_request(
            "POST",
            "/api/cashier/vouchers/redeem",
            {"voucher_code": v_exp["voucher_code"]},
            token=tok,
        )
        assert code_role == 403

    # 14: Legacy customer self-redeem endpoint disabled (403)
    code_old, old_res = _asgi_request(
        "POST",
        f"/api/vouchers/{v_exp['id']}/redeem",
        token=db_ctx["u1_token"],
    )
    assert code_old == 403, old_res

    # 10: Unknown voucher code returns 404
    code_missing, _ = _asgi_request(
        "POST",
        "/api/cashier/vouchers/redeem",
        {"voucher_code": "SR-NONE-0000XX"},
        token=db_ctx["cashier_token"],
    )
    assert code_missing == 404

    # 8: Expired voucher rejected (400) and expiry sync restores stock once
    conn.execute(
        "UPDATE user_vouchers SET expires_at = NOW() - INTERVAL '1 hour' WHERE id = %s",
        (v_exp["id"],),
    )
    code_exp, exp_res = _asgi_request(
        "POST",
        "/api/cashier/vouchers/redeem",
        {"voucher_code": v_exp["voucher_code"]},
        token=db_ctx["cashier_token"],
    )
    assert code_exp == 400, exp_res
    assert conn.execute("SELECT status FROM user_vouchers WHERE id = %s", (v_exp["id"],)).fetchone()["status"] == "expired"
    stock_after_expiry = conn.execute(
        """
        SELECT p.stock, fs.remaining_stock
        FROM flash_sales fs
        JOIN products p ON p.id = fs.product_id
        WHERE fs.id = %s
        """,
        (db_ctx["fs_id"],),
    ).fetchone()

    assert stock_after_expiry["stock"] == stock_before_expiry["stock"] + 1
    assert stock_after_expiry["remaining_stock"] == stock_before_expiry["remaining_stock"] + 1

    # Memanggil redeem lagi tidak boleh mengembalikan stok untuk kedua kalinya.
    code_exp_again, _ = _asgi_request(
        "POST",
        "/api/cashier/vouchers/redeem",
        {"voucher_code": v_exp["voucher_code"]},
        token=db_ctx["cashier_token"],
    )
    assert code_exp_again == 400

    stock_after_second_sync = conn.execute(
        """
        SELECT p.stock, fs.remaining_stock
        FROM flash_sales fs
        JOIN products p ON p.id = fs.product_id
        WHERE fs.id = %s
        """,
        (db_ctx["fs_id"],),
    ).fetchone()

    assert stock_after_second_sync["stock"] == stock_after_expiry["stock"]
    assert stock_after_second_sync["remaining_stock"] == stock_after_expiry["remaining_stock"]

    # 9: Cancelled voucher rejected (409)
    conn.execute(
        "UPDATE user_vouchers SET status = 'cancelled' WHERE id = %s",
        (v_can["id"],),
    )
    code_can, can_res = _asgi_request(
        "POST",
        "/api/cashier/vouchers/redeem",
        {"voucher_code": v_can["voucher_code"]},
        token=db_ctx["cashier_token"],
    )
    assert code_can == 409, can_res


def test_auth_login_roles_token_enforcement_and_kasir_pages(db_ctx):
    conn = db_ctx["conn"]
    pw_hash = auth_mod.hash_password("SandiUji123!")

    conn.execute(
        """
        INSERT INTO users (role_id, name, email, username, password_hash, phone)
        VALUES
            (1, 'Pelanggan Uji', 'pelanggan.uji@example.test', 'pelanggan.uji', %s, '08111111'),
            (2, 'Kasir Uji Login', 'kasir.uji@example.test', 'kasir.uji', %s, '08222222')
        """,
        (pw_hash, pw_hash),
    )

    # 1. Customer login with email still works and includes role='user'
    code_user, user_login = _asgi_request(
        "POST",
        "/api/auth/login",
        {"email": "pelanggan.uji@example.test", "password": "SandiUji123!"},
    )
    assert code_user == 200, user_login
    assert user_login["user"]["role"] == "user"
    user_token = user_login["access_token"]

    # 2. Cashier login with username and with identifier/email returns role='cashier'
    for payload in (
        {"username": "kasir.uji", "password": "SandiUji123!"},
        {"identifier": "kasir.uji", "password": "SandiUji123!"},
        {"identifier": "kasir.uji@example.test", "password": "SandiUji123!"},
    ):
        code_k, k_login = _asgi_request("POST", "/api/auth/login", payload)
        assert code_k == 200, k_login
        assert k_login["user"]["role"] == "cashier"
        assert k_login["token_type"] == "bearer"
        assert k_login["access_token"]

    cashier_token = k_login["access_token"]

    # 3. /api/auth/me validates Bearer token and returns role
    code_me_k, me_k = _asgi_request("GET", "/api/auth/me", token=cashier_token)
    assert code_me_k == 200 and me_k["role"] == "cashier"

    # 4. Missing or invalid token rejected (401) on /api/auth/me and cashier endpoints
    for ep in ("/api/auth/me", "/api/cashier/tenants", "/api/cashier/dashboard", "/api/cashier/transactions"):
        code_no_tok, _ = _asgi_request("GET", ep)
        assert code_no_tok == 401
        code_bad_tok, _ = _asgi_request("GET", ep, token="invalid.token.value")
        assert code_bad_tok == 401

    # 5. User role rejected (403) on cashier endpoints
    for ep in ("/api/cashier/tenants", f"/api/cashier/tenants/{db_ctx['tenant_id']}/products", "/api/cashier/dashboard", "/api/cashier/transactions"):
        code_403, _ = _asgi_request("GET", ep, token=user_token)
        assert code_403 == 403

    # 6. Cashier role allowed on cashier endpoints (dashboard returns 200; transactions returns 501 stub)
    code_t, tenants = _asgi_request("GET", "/api/cashier/tenants", token=cashier_token)
    assert code_t == 200 and any(t["id"] == db_ctx["tenant_id"] for t in tenants)

    code_p, prods = _asgi_request("GET", f"/api/cashier/tenants/{db_ctx['tenant_id']}/products", token=cashier_token)
    assert code_p == 200 and any(p["id"] == db_ctx["product_id"] for p in prods)

    code_d, dash_data = _asgi_request("GET", "/api/cashier/dashboard", token=cashier_token)
    assert code_d == 200
    assert dash_data["demo"] is False
    assert set(dash_data["summary"].keys()) >= {
        "transactions",
        "todayTransactions",
        "revenue",
        "todayRevenue",
        "normalRevenue",
        "activeVouchers",
    }
    code_tx, _ = _asgi_request("GET", "/api/cashier/transactions", token=cashier_token)
    assert code_tx == 501

    # 7. FastAPI serves kasir HTML pages with no-store cache headers and JS/CSS assets
    for page_path in ("/login", "/dashboard", "/pages/tenant.html", "/pages/transaksi.html", "/pages/voucher.html"):
        status_code, hdrs, body = _asgi_raw_request("GET", page_path)
        assert status_code == 200, page_path
        assert "no-store" in hdrs.get("cache-control", "")
        assert b"/js/auth.js" in body

    for asset_path in ("/js/auth.js", "/js/dashboard.js", "/js/login.js", "/js/logout.js", "/css/login.css"):
        status_code, _, _ = _asgi_raw_request("GET", asset_path)
        assert status_code == 200, asset_path


def test_cashier_dashboard_metrics_exclude_voucher_purchases_and_handle_empty(db_ctx):
    conn = db_ctx["conn"]

    # Unauthorized & non-cashier checks
    code_401, _ = _asgi_request("GET", "/api/cashier/dashboard")
    assert code_401 == 401
    for tok in (db_ctx["u1_token"], db_ctx["seller_token"]):
        code_403, _ = _asgi_request("GET", "/api/cashier/dashboard", token=tok)
        assert code_403 == 403

    # Baseline before inserting test POS sales
    code_base, base_dash = _asgi_request(
        "GET", "/api/cashier/dashboard", token=db_ctx["cashier_token"]
    )
    assert code_base == 200
    base_summary = base_dash["summary"]

    # Insert customer voucher_purchase (must NOT count toward cashier POS revenue/transactions)
    vp_tx_id = conn.execute(
        """
        INSERT INTO transactions (
            transaction_code, user_id, cashier_id, transaction_type,
            total_amount, payment_method, payment_status, status, paid_at
        )
        VALUES ('TX-DASH-VP-1', %s, NULL, 'voucher_purchase', 15000, 'online', 'paid', 'completed', NOW())
        RETURNING id
        """,
        (db_ctx["u1_id"],),
    ).fetchone()["id"]
    conn.execute(
        """
        INSERT INTO transaction_items (
            transaction_id, product_id, tenant_id, flash_sale_id,
            product_name, quantity, unit_price, subtotal
        )
        VALUES (%s, %s, %s, %s, 'Menu Uji', 1, 15000, 15000)
        """,
        (int(vp_tx_id), db_ctx["product_id"], db_ctx["tenant_id"], db_ctx["fs_id"]),
    )

    # Insert pending & failed pos_sale (must NOT count toward cashier stats)
    for idx, (pay_st, st) in enumerate((("pending", "pending"), ("failed", "cancelled")), start=1):
        bad_tx_id = conn.execute(
            """
            INSERT INTO transactions (
                transaction_code, user_id, cashier_id, transaction_type,
                total_amount, payment_method, payment_status, status
            )
            VALUES (%s, NULL, %s, 'pos_sale', 30000, 'cash', %s, %s)
            RETURNING id
            """,
            (f"TX-DASH-BAD-{idx}", db_ctx["cashier_id"], pay_st, st),
        ).fetchone()["id"]
        conn.execute(
            """
            INSERT INTO transaction_items (
                transaction_id, product_id, tenant_id, flash_sale_id,
                product_name, quantity, unit_price, subtotal
            )
            VALUES (%s, %s, %s, NULL, 'Menu Uji', 1, 30000, 30000)
            """,
            (int(bad_tx_id), db_ctx["product_id"], db_ctx["tenant_id"]),
        )

    # Dashboard stats should remain identical to baseline
    code_mid, mid_dash = _asgi_request(
        "GET", "/api/cashier/dashboard", token=db_ctx["cashier_token"]
    )
    assert code_mid == 200
    assert mid_dash["summary"] == base_summary

    # Insert 2 successful pos_sale transactions: 1 today (qty 2 = 60000) and 1 two days ago (qty 1 = 30000)
    pos_today_id = conn.execute(
        """
        INSERT INTO transactions (
            transaction_code, user_id, cashier_id, transaction_type,
            total_amount, payment_method, payment_status, status, created_at, paid_at
        )
        VALUES ('TX-DASH-POS-TODAY', NULL, %s, 'pos_sale', 60000, 'cash', 'paid', 'completed', NOW(), NOW())
        RETURNING id
        """,
        (db_ctx["cashier_id"],),
    ).fetchone()["id"]
    conn.execute(
        """
        INSERT INTO transaction_items (
            transaction_id, product_id, tenant_id, flash_sale_id,
            product_name, quantity, unit_price, subtotal
        )
        VALUES (%s, %s, %s, NULL, 'Menu Uji', 2, 30000, 60000)
        """,
        (int(pos_today_id), db_ctx["product_id"], db_ctx["tenant_id"]),
    )

    pos_old_id = conn.execute(
        """
        INSERT INTO transactions (
            transaction_code, user_id, cashier_id, transaction_type,
            total_amount, payment_method, payment_status, status, created_at, paid_at
        )
        VALUES (
            'TX-DASH-POS-OLD', NULL, %s, 'pos_sale', 30000, 'qris', 'paid', 'completed',
            NOW() - INTERVAL '2 days', NOW() - INTERVAL '2 days'
        )
        RETURNING id
        """,
        (db_ctx["cashier_id"],),
    ).fetchone()["id"]
    conn.execute(
        """
        INSERT INTO transaction_items (
            transaction_id, product_id, tenant_id, flash_sale_id,
            product_name, quantity, unit_price, subtotal
        )
        VALUES (%s, %s, %s, NULL, 'Menu Uji', 1, 30000, 30000)
        """,
        (int(pos_old_id), db_ctx["product_id"], db_ctx["tenant_id"]),
    )

    p_stock_before = conn.execute(
        "SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)
    ).fetchone()["stock"]
    fs_stock_before = conn.execute(
        "SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)
    ).fetchone()["remaining_stock"]

    code_after, after_dash = _asgi_request(
        "GET", "/api/cashier/dashboard", token=db_ctx["cashier_token"]
    )
    assert code_after == 200
    assert after_dash["summary"]["transactions"] == base_summary["transactions"] + 2
    assert after_dash["summary"]["todayTransactions"] == base_summary["todayTransactions"] + 1
    assert after_dash["summary"]["revenue"] == base_summary["revenue"] + 90000
    assert after_dash["summary"]["todayRevenue"] == base_summary["todayRevenue"] + 60000
    assert after_dash["summary"]["normalRevenue"] == base_summary["normalRevenue"] + 90000

    tenant_entry = next(t for t in after_dash["tenants"] if t["id"] == db_ctx["tenant_id"])
    assert tenant_entry["transactions"] == 2
    assert tenant_entry["todayTransactions"] == 1
    assert tenant_entry["revenue"] == 90000
    assert tenant_entry["todayRevenue"] == 60000
    assert tenant_entry["normalRevenue"] == 90000
    assert tenant_entry["stock"] == 5

    menu_entry = next(m for m in after_dash["menus"] if m["id"] == db_ctx["product_id"])
    assert menu_entry["sold"] == 3
    assert menu_entry["tenant"] == "Tenant Uji"

    # Dashboard must never modify product or flash sale stocks
    assert conn.execute("SELECT stock FROM products WHERE id = %s", (db_ctx["product_id"],)).fetchone()["stock"] == p_stock_before
    assert conn.execute("SELECT remaining_stock FROM flash_sales WHERE id = %s", (db_ctx["fs_id"],)).fetchone()["remaining_stock"] == fs_stock_before

    # Truly empty DB check inside SAVEPOINT
    conn.execute("DELETE FROM user_vouchers")
    conn.execute("DELETE FROM transaction_items")
    conn.execute("DELETE FROM transactions")
    conn.execute("DELETE FROM flash_sales")
    conn.execute("DELETE FROM products")
    conn.execute("DELETE FROM tenants")

    code_empty, empty_dash = _asgi_request(
        "GET", "/api/cashier/dashboard", token=db_ctx["cashier_token"]
    )
    assert code_empty == 200
    assert empty_dash["tenants"] == []
    assert empty_dash["menus"] == []
    assert empty_dash["summary"] == {
        "transactions": 0,
        "todayTransactions": 0,
        "revenue": 0,
        "todayRevenue": 0,
        "normalRevenue": 0,
        "activeVouchers": 0,
    }


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
