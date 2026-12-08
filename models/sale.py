from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from database.db import get_db
from models.product import ProductModel
from utils import to_decimal


class SaleModel:
    @staticmethod
    def get_all(search=""):
        db = get_db()
        sql = """
            SELECT s.*, c.customer_name, c.phone AS customer_phone, c.village
            FROM sales s
            JOIN customers c ON s.customer_id = c.customer_id
            WHERE 1=1
        """
        params = []
        if search:
            sql += " AND (s.invoice_number LIKE ? OR c.customer_name LIKE ? OR c.phone LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like, like])
        sql += " ORDER BY s.sale_date DESC, s.sale_id DESC"
        return db.execute(sql, params).fetchall()

    @staticmethod
    def get_by_id(sale_id):
        db = get_db()
        sale = db.execute(
            """SELECT s.*, c.customer_name, c.phone AS customer_phone, c.village, c.address AS customer_address
               FROM sales s
               JOIN customers c ON s.customer_id = c.customer_id
               WHERE s.sale_id = ?""",
            (sale_id,),
        ).fetchone()
        if not sale:
            return None, [], []
        items = db.execute(
            """SELECT si.*, p.product_name, p.unit, p.company_name
               FROM sale_items si
               JOIN products p ON si.product_id = p.product_id
               WHERE si.sale_id = ?""",
            (sale_id,),
        ).fetchall()
        payments = db.execute(
            "SELECT * FROM payments WHERE sale_id = ? ORDER BY payment_date DESC",
            (sale_id,),
        ).fetchall()
        return sale, items, payments

    @staticmethod
    def create_sale(
        customer_id,
        invoice_number,
        items,
        discount="0.00",
        payment_method="Cash",
        paid_amount=None,
        notes="",
        user_id=None,
    ):
        db = get_db()
        if not items:
            raise ValueError("Please add at least one product to the bill.")

        dup = db.execute(
            "SELECT sale_id FROM sales WHERE invoice_number = ?", (invoice_number,)
        ).fetchone()
        if dup:
            raise ValueError(f"Invoice number '{invoice_number}' already exists.")

        subtotal = Decimal("0.00")
        total_tax = Decimal("0.00")
        prepared = []

        for item in items:
            pid = int(item["product_id"])
            qty = int(item["quantity"])
            if qty <= 0:
                raise ValueError("Quantity must be greater than zero.")

            product = db.execute(
                "SELECT * FROM products WHERE product_id = ? AND is_active = 1", (pid,)
            ).fetchone()
            if not product:
                raise ValueError(f"Product ID {pid} not found or inactive.")

            saleable = ProductModel.get_saleable_stock(pid)
            if qty > saleable:
                raise ValueError(
                    f"Insufficient non-expired stock for '{product['product_name']}'. Available: {saleable}, Requested: {qty}."
                )

            selling_price = to_decimal(item.get("selling_price") or product["selling_price"])
            purchase_price = to_decimal(product["purchase_price"])
            gst_rate = to_decimal(product["gst_rate"])
            line_sub = (selling_price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            line_tax = (line_sub * gst_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            subtotal += line_sub
            total_tax += line_tax
            prepared.append({
                "product_id": pid,
                "quantity": qty,
                "purchase_price": purchase_price,
                "selling_price": selling_price,
                "gst_rate": gst_rate,
                "tax_amount": line_tax,
                "subtotal": line_sub,
            })

        disc = to_decimal(discount)
        if disc < 0:
            disc = Decimal("0.00")
        if disc > subtotal:
            disc = subtotal

        grand_total = (subtotal - disc + total_tax).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if payment_method == "Credit / Udhar":
            paid = to_decimal(paid_amount) if paid_amount not in (None, "") else Decimal("0.00")
        else:
            paid = to_decimal(paid_amount) if paid_amount not in (None, "") else grand_total

        if paid >= grand_total:
            paid = grand_total
            payment_status = "Paid"
        elif paid > 0:
            payment_status = "Partial"
        else:
            payment_status = "Pending"

        today_str = date.today().isoformat()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        try:
            cur = db.execute(
                """INSERT INTO sales
                   (customer_id, invoice_number, sale_date, subtotal, discount, tax_amount, total_amount, paid_amount, payment_method, payment_status, notes, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    customer_id,
                    invoice_number,
                    now_str,
                    float(subtotal),
                    float(disc),
                    float(total_tax),
                    float(grand_total),
                    float(paid),
                    payment_method,
                    payment_status,
                    notes,
                    user_id,
                ),
            )
            sale_id = cur.lastrowid

            for it in prepared:
                # Deduct from non-expired batches (FEFO order)
                remaining_to_deduct = it["quantity"]
                first_batch_id = None
                batches = db.execute(
                    """SELECT * FROM product_batches
                       WHERE product_id = ? AND is_active = 1 AND quantity > 0
                         AND (expiry_date IS NULL OR expiry_date >= ?)
                       ORDER BY CASE WHEN expiry_date IS NULL THEN 1 ELSE 0 END, expiry_date ASC, batch_id ASC""",
                    (it["product_id"], today_str),
                ).fetchall()

                for b in batches:
                    if remaining_to_deduct <= 0:
                        break
                    if first_batch_id is None:
                        first_batch_id = b["batch_id"]
                    take = min(b["quantity"], remaining_to_deduct)
                    db.execute(
                        "UPDATE product_batches SET quantity = quantity - ? WHERE batch_id = ?",
                        (take, b["batch_id"]),
                    )
                    remaining_to_deduct -= take

                db.execute(
                    """INSERT INTO sale_items
                       (sale_id, product_id, batch_id, quantity, purchase_price, selling_price, gst_rate, tax_amount, subtotal)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        sale_id,
                        it["product_id"],
                        first_batch_id,
                        it["quantity"],
                        float(it["purchase_price"]),
                        float(it["selling_price"]),
                        float(it["gst_rate"]),
                        float(it["tax_amount"]),
                        float(it["subtotal"]),
                    ),
                )

                db.execute(
                    "UPDATE products SET quantity = quantity - ? WHERE product_id = ?",
                    (it["quantity"], it["product_id"]),
                )

                db.execute(
                    """INSERT INTO stock_movements
                       (product_id, batch_id, movement_type, quantity, reference_id, remarks, created_by)
                       VALUES (?, ?, 'SALE', ?, ?, ?, ?)""",
                    (
                        it["product_id"],
                        first_batch_id,
                        -it["quantity"],
                        sale_id,
                        f"Sale Invoice {invoice_number}",
                        user_id,
                    ),
                )

            if paid > 0:
                db.execute(
                    """INSERT INTO payments
                       (sale_id, customer_id, amount, payment_method, payment_date, reference_number, notes, recorded_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        sale_id,
                        customer_id,
                        float(paid),
                        payment_method,
                        now_str,
                        f"RCPT-{invoice_number}",
                        "Payment at billing",
                        user_id,
                    ),
                )

            db.commit()
            return sale_id
        except Exception:
            db.rollback()
            raise
