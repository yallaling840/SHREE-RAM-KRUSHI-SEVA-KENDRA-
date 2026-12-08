from datetime import date, timedelta
from database.db import get_db


class ProductModel:
    @staticmethod
    def get_all(search="", category_id=None, include_inactive=False):
        db = get_db()
        sql = """
            SELECT p.*, c.category_name,
                   COALESCE((
                       SELECT SUM(b.quantity)
                       FROM product_batches b
                       WHERE b.product_id = p.product_id
                         AND b.is_active = 1
                         AND (b.expiry_date IS NULL OR b.expiry_date >= ?)
                   ), p.quantity) AS saleable_quantity
            FROM products p
            JOIN categories c ON p.category_id = c.category_id
            WHERE 1=1
        """
        params = [date.today().isoformat()]
        if not include_inactive:
            sql += " AND p.is_active = 1"
        if search:
            sql += " AND (p.product_name LIKE ? OR p.company_name LIKE ? OR c.category_name LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like, like])
        if category_id:
            sql += " AND p.category_id = ?"
            params.append(category_id)
        sql += " ORDER BY p.product_name ASC"
        return db.execute(sql, params).fetchall()

    @staticmethod
    def get_by_id(product_id):
        db = get_db()
        return db.execute(
            """SELECT p.*, c.category_name
               FROM products p
               JOIN categories c ON p.category_id = c.category_id
               WHERE p.product_id = ?""",
            (product_id,),
        ).fetchone()

    @staticmethod
    def get_saleable_stock(product_id):
        db = get_db()
        today_str = date.today().isoformat()
        batch_row = db.execute(
            """SELECT COALESCE(SUM(quantity), 0) AS qty, COUNT(*) AS batch_cnt
               FROM product_batches
               WHERE product_id = ? AND is_active = 1""",
            (product_id,),
        ).fetchone()
        if batch_row and batch_row["batch_cnt"] > 0:
            non_exp = db.execute(
                """SELECT COALESCE(SUM(quantity), 0) AS qty
                   FROM product_batches
                   WHERE product_id = ? AND is_active = 1
                     AND (expiry_date IS NULL OR expiry_date >= ?)""",
                (product_id, today_str),
            ).fetchone()
            return int(non_exp["qty"]) if non_exp else 0
        prod = db.execute(
            "SELECT quantity FROM products WHERE product_id = ?", (product_id,)
        ).fetchone()
        return int(prod["quantity"]) if prod else 0

    @staticmethod
    def get_low_stock():
        db = get_db()
        return db.execute(
            """SELECT p.*, c.category_name
               FROM products p
               JOIN categories c ON p.category_id = c.category_id
               WHERE p.is_active = 1 AND p.quantity <= p.min_stock
               ORDER BY p.quantity ASC"""
        ).fetchall()

    @staticmethod
    def get_expiring_batches(days=30):
        db = get_db()
        cutoff = (date.today() + timedelta(days=days)).isoformat()
        return db.execute(
            """SELECT b.*, p.product_name, p.unit, c.category_name
               FROM product_batches b
               JOIN products p ON b.product_id = p.product_id
               JOIN categories c ON p.category_id = c.category_id
               WHERE b.is_active = 1 AND b.quantity > 0
                 AND b.expiry_date IS NOT NULL
                 AND b.expiry_date <= ?
               ORDER BY b.expiry_date ASC""",
            (cutoff,),
        ).fetchall()

    @staticmethod
    def get_batches(product_id=None):
        db = get_db()
        sql = """
            SELECT b.*, p.product_name, p.unit
            FROM product_batches b
            JOIN products p ON b.product_id = p.product_id
            WHERE b.is_active = 1
        """
        params = []
        if product_id:
            sql += " AND b.product_id = ?"
            params.append(product_id)
        sql += " ORDER BY b.expiry_date ASC, b.batch_id DESC"
        return db.execute(sql, params).fetchall()
