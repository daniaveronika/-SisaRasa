
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException

from backend.database import get_connection
from .auth import require_kasir
from .schemas import CheckoutRequest
from .voucher import VOUCHERS, get_vouchers


router = APIRouter(tags=["Transaksi Kasir"])


def _money(value):
    return int(Decimal(str(value)).quantize(
        Decimal("1"),
        rounding=ROUND_HALF_UP,
    ))


def _build_state(conn):
    tenants = conn.execute(
        """
        SELECT id, name
        FROM tenants
        ORDER BY id
        """
    ).fetchall()

    products = conn.execute(
        """
        WITH flash_stock AS (
            SELECT
                product_id,
                tenant_id,
                COALESCE(SUM(remaining_stock), 0) AS allocated_stock
            FROM flash_sales
            WHERE is_active = TRUE
              AND starts_at <= NOW()
              AND ends_at >= NOW()
              AND remaining_stock > 0
              AND (
                  best_before IS NULL
                  OR best_before >= CURRENT_DATE
              )
            GROUP BY product_id, tenant_id
        )
        SELECT
            p.id,
            p.tenant_id AS "tenantId",
            p.name,
            p.category,
            p.description,
            p.price,
            GREATEST(
                p.stock - COALESCE(fs.allocated_stock, 0),
                0
            ) AS stock,
            p.image_url AS image
        FROM products p
        LEFT JOIN flash_stock fs
          ON fs.product_id = p.id
         AND fs.tenant_id = p.tenant_id
        WHERE p.is_available = TRUE
        ORDER BY p.tenant_id, p.id
        """
    ).fetchall()

    order_rows = conn.execute(
        """
        SELECT
            id,
            transaction_code,
            total_amount,
            payment_method,
            voucher_code,
            created_at
        FROM transactions
        WHERE transaction_type = 'pos_sale'
          AND payment_status = 'paid'
          AND status = 'completed'
        ORDER BY created_at DESC
        LIMIT 100
        """
    ).fetchall()

    order_ids = [row["id"] for row in order_rows]
    items_by_order = {order_id: [] for order_id in order_ids}

    if order_ids:
        item_rows = conn.execute(
            """
            SELECT
                transaction_id,
                product_name,
                quantity
            FROM transaction_items
            WHERE transaction_id = ANY(%s)
            ORDER BY id
            """,
            (order_ids,),
        ).fetchall()

        for item in item_rows:
            items_by_order[item["transaction_id"]].append({
                "name": item["product_name"],
                "quantity": int(item["quantity"]),
            })

    orders = []

    for row in order_rows:
        orders.append({
            "id": row["transaction_code"],
            "createdAt": row["created_at"].isoformat(),
            "items": items_by_order[row["id"]],
            "payment": row["payment_method"],
            "voucher": row["voucher_code"] or "",
            "total": _money(row["total_amount"]),
        })

    return {
        "tenants": [
            {
                "id": int(row["id"]),
                "name": row["name"] or "",
            }
            for row in tenants
        ],
        "products": [
            {
                "id": int(row["id"]),
                "tenantId": int(row["tenantId"]),
                "name": row["name"] or "",
                "category": row["category"] or "",
                "description": row["description"] or "",
                "price": _money(row["price"]),
                "stock": int(row["stock"]),
                "image": row["image"] or "",
            }
            for row in products
        ],
        "orders": orders,
        "vouchers": get_vouchers(conn),
    }


@router.get("/transactions")
def get_transactions(user=Depends(require_kasir)):
    with get_connection() as conn:
        return _build_state(conn)


@router.post("/transactions")
def checkout(
    payload: CheckoutRequest,
    user=Depends(require_kasir),
):
    quantities = {}

    for item in payload.items:
        quantities[item.id] = (
            quantities.get(item.id, 0) + item.quantity
        )

    if not quantities:
        raise HTTPException(400, "Keranjang masih kosong.")

    voucher_code = (
        payload.voucher.strip().upper()
        if payload.voucher
        else None
    )

    voucher_definition = None

    if voucher_code:
        voucher_definition = next(
            (
                item for item in VOUCHERS
                if item[2] == voucher_code
            ),
            None,
        )

        if not voucher_definition:
            raise HTTPException(400, "Kode voucher tidak valid.")

    with get_connection() as conn:
        # Mengunci kuota voucher agar tidak terpakai melebihi batas.
        if voucher_code:
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (voucher_code,),
            )

            used = conn.execute(
                """
                SELECT COUNT(*) AS total
                FROM transactions
                WHERE transaction_type = 'pos_sale'
                  AND payment_status = 'paid'
                  AND status = 'completed'
                  AND voucher_code = %s
                """,
                (voucher_code,),
            ).fetchone()["total"]

            if used >= 30:
                raise HTTPException(
                    400,
                    "Kuota voucher sudah habis.",
                )

        subtotal = Decimal("0")
        prepared_items = []

        for product_id in sorted(quantities):
            quantity = quantities[product_id]

            product = conn.execute(
                """
                SELECT
                    id,
                    tenant_id,
                    name,
                    price,
                    stock
                FROM products
                WHERE id = %s
                  AND is_available = TRUE
                FOR UPDATE
                """,
                (product_id,),
            ).fetchone()

            if not product:
                raise HTTPException(
                    404,
                    f"Produk dengan ID {product_id} tidak ditemukan.",
                )

            flash_stock = conn.execute(
                """
                SELECT COALESCE(SUM(remaining_stock), 0) AS allocated
                FROM flash_sales
                WHERE product_id = %s
                  AND tenant_id = %s
                  AND is_active = TRUE
                  AND starts_at <= NOW()
                  AND ends_at >= NOW()
                  AND remaining_stock > 0
                  AND (
                      best_before IS NULL
                      OR best_before >= CURRENT_DATE
                  )
                """,
                (product_id, product["tenant_id"]),
            ).fetchone()

            normal_stock = max(
                0,
                int(product["stock"]) - int(flash_stock["allocated"]),
            )

            if quantity > normal_stock:
                raise HTTPException(
                    400,
                    f"Stok reguler {product['name']} tidak mencukupi. "
                    f"Tersedia: {normal_stock}.",
                )

            unit_price = Decimal(str(product["price"]))
            item_subtotal = unit_price * quantity
            subtotal += item_subtotal

            prepared_items.append({
                "id": product["id"],
                "tenant_id": product["tenant_id"],
                "name": product["name"],
                "quantity": quantity,
                "unit_price": unit_price,
                "subtotal": item_subtotal,
            })

        discount = Decimal("0")

        if voucher_definition:
            percent = voucher_definition[3]
            discount = (
                subtotal * Decimal(percent) / Decimal(100)
            ).quantize(
                Decimal("1"),
                rounding=ROUND_HALF_UP,
            )

        total = subtotal - discount

        transaction_code = (
            "TRX-" + uuid4().hex[:12].upper()
        )

        transaction = conn.execute(
            """
            INSERT INTO transactions (
                transaction_code,
                user_id,
                cashier_id,
                transaction_type,
                total_amount,
                payment_method,
                payment_status,
                status,
                voucher_code,
                discount_amount,
                created_at,
                paid_at
            )
            VALUES (
                %s, NULL, %s, 'pos_sale', %s,
                %s, 'paid', 'completed',
                %s, %s, NOW(), NOW()
            )
            RETURNING id
            """,
            (
                transaction_code,
                user["id"],
                total,
                payload.payment,
                voucher_code,
                discount,
            ),
        ).fetchone()

        transaction_id = transaction["id"]

        for item in prepared_items:
            updated = conn.execute(
                """
                UPDATE products
                SET stock = stock - %s,
                    updated_at = NOW()
                WHERE id = %s
                  AND tenant_id = %s
                  AND stock >= %s
                RETURNING id
                """,
                (
                    item["quantity"],
                    item["id"],
                    item["tenant_id"],
                    item["quantity"],
                ),
            ).fetchone()

            if not updated:
                raise HTTPException(
                    409,
                    f"Stok {item['name']} berubah. Silakan muat ulang.",
                )

            conn.execute(
                """
                INSERT INTO transaction_items (
                    transaction_id,
                    product_id,
                    tenant_id,
                    flash_sale_id,
                    product_name,
                    quantity,
                    unit_price,
                    subtotal,
                    created_at
                )
                VALUES (%s, %s, %s, NULL, %s, %s, %s, %s, NOW())
                """,
                (
                    transaction_id,
                    item["id"],
                    item["tenant_id"],
                    item["name"],
                    item["quantity"],
                    item["unit_price"],
                    item["subtotal"],
                ),
            )

        conn.commit()

        order = {
            "id": transaction_code,
            "total": _money(total),
            "payment": payload.payment,
        }

        data = _build_state(conn)

    return {
        "message": "Transaksi berhasil disimpan.",
        "data": data,
        "order": order,
    }
