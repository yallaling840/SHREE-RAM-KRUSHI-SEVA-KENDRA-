from decimal import Decimal
from database.db import get_db
from utils import to_decimal


class PurchaseModel:
    @staticmethod
    def get_all(search=""):
        db = get_db()
        sql = """
            SELECT p.*, s.supplier_name, s.company_name
            FROM purchases p
            JOIN suppliers s ON p.supplier_id = s.supplier_id
            WHERE 1=1
        """
        params = []
        if search:
            sql += " AND (p.invoice_number LIKE ? OR s.supplier_name LIKE ? OR s.company_name LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like, like])
        sql += " ORDER BY p.purchase_date DESC, p.purchase_id DESC"
        return db.execute(sql, params).fetchall()

    @staticmethod
    def get_by_id(purchase_id):
        db = get_db()
        purchase = db.execute(
            """SELECT p.*, s.supplier_name, s.company_name, s.phone AS supplier_phone, s.address AS supplier_address
               FROM purchases p
               JOIN suppliers s ON p.supplier_id = s.supplier_id
               WHERE p.purchase_id = ?""",
            (purchase_id,),
        ).fetchone()
        if not purchase:
            return None, []
        items = db.execute(
            """SELECT pi.*, pr.product_name, pr.unit
               FROM purchase_items pi
               JOIN products pr ON pi.product_id = pr.product_id
               WHERE pi.purchase_id = ?""",
            (purchase_id,),
        ).fetchall()
        return purchase, items

    @staticmethod
    def create_purchase(supplier_id, invoice_number, purchase_date, items, paid_amount=None, notes="", user_id=None):
        db = get_db()
        if not items:
            raise ValueError("At least one product item is required.")

        existing = db.execute(
            "SELECT purchase_id FROM purchases WHERE invoice_number = ?", (invoice_number,)
        ).fetchone()
        if existing:
            raise ValueError(f"Purchase invoice number '{invoice_number}' already exists.")

        total_amount = Decimal("0.00")
        prepared_items = []
        for item in items:
            qty = int(item["quantity"])
            if qty <= 0:
                raise ValueError("Quantity must be greater than zero.")
            price = to_decimal(item["purchase_price"])
            if price < 0:
                raise ValueError("Purchase price cannot be negative.")
            subtotal = (price * qty).quantize(Decimal("0.01"))
            total_amount += subtotal
            prepared_items.append({
                "product_id": int(item["product_id"]),
                "batch_number": (item.get("batch_number") or f"BATCH-{invoice_number}").strip(),
                "mfg_date": item.get("mfg_date") or None,
                "expiry_date": item.get("expiry_date") or None,
                "quantity": qty,
                "purchase_price": price,
                "subtotal": subtotal,
            })

        paid = to_decimal(paid_amount) if paid_amount is not None and paid_amount != "" else total_amount
        if paid >= total_amount:
            paid = total_amount
            payment_status = "Paid"
        elif paid > 0:
            payment_status = "Partial"
        else:
            payment_status = "Pending"

        try:
            cur = db.execute(
                """INSERT INTO purchases
                   (supplier_id, invoice_number, purchase_date, total_amount, paid_amount, payment_status, notes, created_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (supplier_id, invoice_number, purchase_date, float(total_amount), float(paid), payment_status, notes, user_id),
            )
            purchase_id = cur.lastrowid

            for it in prepared_items:
                db.execute(
                    """INSERT INTO purchase_items
                       (purchase_id, product_id, batch_number, mfg_date, expiry_date, quantity, purchase_price, subtotal)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        purchase_id,
                        it["product_id"],
                        it["batch_number"],
                        it["mfg_date"],
                        it["expiry_date"],
                        it["quantity"],
                        float(it["purchase_price"]),
                        float(it["subtotal"]),
                    ),
                )
                # Update product quantity and latest purchase price
                db.execute(
                    "UPDATE products SET quantity = quantity + ?, purchase_price = ? WHERE product_id = ?",
                    (it["quantity"], float(it["purchase_price"]), it["product_id"]),
                )
                # Create batch record
                bcur = db.execute(
                    """INSERT INTO product_batches
                       (product_id, batch_number, mfg_date, expiry_date, quantity, purchase_price)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        it["product_id"],
                        it["batch_number"],
                        it["mfg_date"],
                        it["expiry_date"],
                        it["quantity"],
                        float(it["purchase_price"]),
                    ),
                )
                # Log stock movement
                db.execute(
                    """INSERT INTO stock_movements
                       (product_id, batch_id, movement_type, quantity, reference_id, remarks, created_by)
                       VALUES (?, ?, 'PURCHASE', ?, ?, ?, ?)""",
                    (
                        it["product_id"],
                        bcur.lastrowid,
                        it["quantity"],
                        purchase_id,
                        f"Purchase Invoice {invoice_number}",
                        user_id,
                    ),
                )

            db.commit()
            return purchase_id
        except Exception:
            db.rollback()
            raise
