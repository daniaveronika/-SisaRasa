
from backend.database import get_connection


class SellerStore:

    # =========================================
    # PRODUCT
    # =========================================

    PRODUCT_SELECT = """
        SELECT
            id,
            tenant_id AS "tenantId",
            name,
            category,
            description,
            price,
            stock,
            image_url AS image,
            is_available AS available,
            is_featured AS "isFeatured"
        FROM products
    """

    def get_products(self, tenant_id: int):
        with get_connection() as conn:
            rows = conn.execute(
                self.PRODUCT_SELECT + """
                WHERE tenant_id = %s
                ORDER BY id DESC
                """,
                (tenant_id,),
            ).fetchall()

        return [dict(row) for row in rows]

    def get_product(self, tenant_id: int, product_id: int):
        with get_connection() as conn:
            row = conn.execute(
                self.PRODUCT_SELECT + """
                WHERE tenant_id = %s AND id = %s
                """,
                (tenant_id, product_id),
            ).fetchone()

        return dict(row) if row else None

    def create_product(self, tenant_id: int, payload):
        with get_connection() as conn:
            row = conn.execute(
                """
                INSERT INTO products (
                    tenant_id,
                    name,
                    category,
                    description,
                    price,
                    stock,
                    image_url,
                    is_available,
                    is_featured,
                    created_at,
                    updated_at
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, FALSE, NOW(), NOW()
                )
                RETURNING
                    id,
                    tenant_id AS "tenantId",
                    name,
                    category,
                    description,
                    price,
                    stock,
                    image_url AS image,
                    is_available AS available,
                    is_featured AS "isFeatured"
                """,
                (
                    tenant_id,
                    payload.name,
                    payload.category,
                    payload.description,
                    payload.price,
                    payload.stock,
                    payload.image,
                    payload.available,
                ),
            ).fetchone()

            conn.commit()

        return dict(row)

    def update_product(
        self,
        tenant_id: int,
        product_id: int,
        payload,
    ):
        updates = payload.model_dump(exclude_unset=True)

        column_map = {
            "name": "name",
            "category": "category",
            "description": "description",
            "price": "price",
            "stock": "stock",
            "image": "image_url",
            "available": "is_available",
        }

        assignments = []
        values = []

        for key, value in updates.items():
            if key not in column_map or value is None:
                continue

            assignments.append(f"{column_map[key]} = %s")
            values.append(value)

        if not assignments:
            return self.get_product(tenant_id, product_id)

        assignments.append("updated_at = NOW()")
        values.extend([tenant_id, product_id])

        sql = f"""
            UPDATE products
            SET {", ".join(assignments)}
            WHERE tenant_id = %s
              AND id = %s
            RETURNING
                id,
                tenant_id AS "tenantId",
                name,
                category,
                description,
                price,
                stock,
                image_url AS image,
                is_available AS available,
                is_featured AS "isFeatured"
        """

        with get_connection() as conn:
            row = conn.execute(sql, values).fetchone()
            conn.commit()

        return dict(row) if row else None

    def delete_product(self, tenant_id: int, product_id: int):
        with get_connection() as conn:
            row = conn.execute(
                """
                UPDATE products
                SET is_available = FALSE,
                    updated_at = NOW()
                WHERE tenant_id = %s
                  AND id = %s
                RETURNING id
                """,
                (tenant_id, product_id),
            ).fetchone()

            conn.commit()

        return row is not None

    # =========================================
    # PRODUCTION
    # =========================================

    def get_productions(self, tenant_id: int):
        with get_connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    pr.id,
                    pr.product_id AS "productId",
                    p.name AS product,
                    pr.produced,
                    pr.sold,
                    pr.leftover,
                    pr.production_date AS date,
                    pr.weather,
                    pr.is_holiday AS holiday,
                    pr.created_at
                FROM production_records pr
                JOIN products p
                  ON p.id = pr.product_id
                 AND p.tenant_id = pr.tenant_id
                WHERE pr.tenant_id = %s
                ORDER BY pr.production_date DESC, pr.id DESC
                """,
                (tenant_id,),
            ).fetchall()

        return [
            {
                **dict(row),
                "date": row["date"].isoformat(),
            }
            for row in rows
        ]

    def create_production(self, tenant_id: int, payload):
        with get_connection() as conn:
            product = conn.execute(
                """
                SELECT id
                FROM products
                WHERE id = %s AND tenant_id = %s
                """,
                (payload.productId, tenant_id),
            ).fetchone()

            if not product:
                return None

            row = conn.execute(
                """
                INSERT INTO production_records (
                    tenant_id,
                    product_id,
                    produced,
                    sold,
                    leftover,
                    production_date,
                    weather,
                    is_holiday,
                    created_at
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, NOW()
                )
                RETURNING id
                """,
                (
                    tenant_id,
                    payload.productId,
                    payload.produced,
                    payload.sold,
                    payload.leftover,
                    payload.date,
                    payload.weather,
                    payload.holiday,
                ),
            ).fetchone()

            conn.commit()

        return row["id"]

    # =========================================
    # SALES
    # =========================================

    def get_sales_history(
        self,
        tenant_id: int,
        product_id=None,
        from_date=None,
        to_date=None,
    ):
        conditions = [
            "ti.tenant_id = %s",
            "tx.transaction_type = 'pos_sale'",
            "tx.payment_status = 'paid'",
            "tx.status = 'completed'",
        ]

        params = [tenant_id]

        if product_id is not None:
            conditions.append("ti.product_id = %s")
            params.append(product_id)

        if from_date:
            conditions.append(
                "COALESCE(tx.paid_at, tx.created_at)::date >= %s"
            )
            params.append(from_date)

        if to_date:
            conditions.append(
                "COALESCE(tx.paid_at, tx.created_at)::date <= %s"
            )
            params.append(to_date)

        where_sql = " AND ".join(conditions)

        with get_connection() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    tx.id AS transaction_id,
                    tx.transaction_code,
                    COALESCE(
                        tx.paid_at,
                        tx.created_at
                    ) AS transaction_date,
                    ti.product_id,
                    ti.product_name,
                    ti.quantity,
                    ti.unit_price,
                    ti.subtotal
                FROM transaction_items ti
                JOIN transactions tx
                  ON tx.id = ti.transaction_id
                WHERE {where_sql}
                ORDER BY transaction_date DESC
                """,
                params,
            ).fetchall()

        result = []

        for row in rows:
            result.append({
                "transactionId": row["transaction_code"],
                "transaction_id": row["transaction_id"],
                "productId": row["product_id"],
                "product": row["product_name"],
                "quantity": int(row["quantity"]),
                "price": float(row["unit_price"]),
                "total": float(row["subtotal"]),
                "date": row["transaction_date"].isoformat(),
            })

        return result

    # =========================================
    # FLASH SALE
    # =========================================

    FLASH_SELECT = """
        SELECT
            fs.id,
            fs.tenant_id AS "tenantId",
            fs.product_id AS "productId",
            p.name AS product,
            p.price AS "normalPrice",
            fs.discount_price AS "discountPrice",
            fs.initial_stock AS stock,
            fs.remaining_stock AS remaining,
            fs.starts_at AS "startAt",
            fs.ends_at AS "endAt",
            fs.best_before AS "bestBefore",
            fs.is_active AS active
        FROM flash_sales fs
        JOIN products p
          ON p.id = fs.product_id
         AND p.tenant_id = fs.tenant_id
    """

    def get_flash_sales(self, tenant_id: int):
        with get_connection() as conn:
            rows = conn.execute(
                self.FLASH_SELECT + """
                WHERE fs.tenant_id = %s
                ORDER BY fs.id DESC
                """,
                (tenant_id,),
            ).fetchall()

        return [dict(row) for row in rows]

    def get_flash_sale(self, tenant_id: int, flash_sale_id: int):
        with get_connection() as conn:
            row = conn.execute(
                self.FLASH_SELECT + """
                WHERE fs.tenant_id = %s
                  AND fs.id = %s
                """,
                (tenant_id, flash_sale_id),
            ).fetchone()

        return dict(row) if row else None

    def create_flash_sale(
        self,
        tenant_id: int,
        payload,
        product,
    ):
        with get_connection() as conn:
            with conn.transaction():
                locked_product = conn.execute(
                    """
                    SELECT id, stock, price
                    FROM products
                    WHERE id = %s AND tenant_id = %s
                    FOR UPDATE
                    """,
                    (payload.productId, tenant_id),
                ).fetchone()

                if not locked_product:
                    raise ValueError("Produk tidak ditemukan.")

                allocated = conn.execute(
                    """
                    SELECT COALESCE(
                        SUM(remaining_stock), 0
                    ) AS total
                    FROM flash_sales
                    WHERE product_id = %s
                      AND tenant_id = %s
                      AND is_active = TRUE
                      AND starts_at <= NOW()
                      AND ends_at >= NOW()
                    """,
                    (payload.productId, tenant_id),
                ).fetchone()["total"]

                available_stock = (
                    int(locked_product["stock"]) - int(allocated)
                )

                if payload.stock > available_stock:
                    raise ValueError(
                        "Stok Flash Sale melebihi stok produk tersedia."
                    )

                row = conn.execute(
                    """
                    INSERT INTO flash_sales (
                        product_id,
                        tenant_id,
                        discount_price,
                        initial_stock,
                        remaining_stock,
                        best_before,
                        starts_at,
                        ends_at,
                        is_active,
                        created_at,
                        updated_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, NOW(), NOW()
                    )
                    RETURNING id
                    """,
                    (
                        payload.productId,
                        tenant_id,
                        payload.discountPrice,
                        payload.stock,
                        payload.stock,
                        payload.bestBefore,
                        payload.startAt,
                        payload.endAt,
                        payload.active,
                    ),
                ).fetchone()

        return self.get_flash_sale(tenant_id, row["id"])

    def update_flash_sale(
        self,
        tenant_id: int,
        flash_sale_id: int,
        active: bool,
    ):
        with get_connection() as conn:
            row = conn.execute(
                """
                UPDATE flash_sales
                SET is_active = %s,
                    updated_at = NOW()
                WHERE tenant_id = %s
                  AND id = %s
                RETURNING id
                """,
                (active, tenant_id, flash_sale_id),
            ).fetchone()

            conn.commit()

        if not row:
            return None

        return self.get_flash_sale(tenant_id, row["id"])

    # =========================================
    # DASHBOARD
    # =========================================

    def get_dashboard_data(self, tenant_id: int):
        products = self.get_products(tenant_id)
        flash_sales = self.get_flash_sales(tenant_id)
        sales = self.get_sales_history(tenant_id)
        productions = self.get_productions(tenant_id)

        return {
            "products": products,
            "flashSales": flash_sales,
            "sales": sales,
            "production": productions,
        }


seller_store = SellerStore()
