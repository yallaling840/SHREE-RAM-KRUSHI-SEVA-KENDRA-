from database.db import get_db


class CustomerModel:
    @staticmethod
    def get_all(search=""):
        db = get_db()
        sql = """
            SELECT c.*,
                   COALESCE((SELECT SUM(s.total_amount) FROM sales s WHERE s.customer_id = c.customer_id), 0) AS total_purchases,
                   COALESCE((SELECT SUM(s.total_amount - s.paid_amount) FROM sales s WHERE s.customer_id = c.customer_id), 0) AS pending_balance
            FROM customers c
            WHERE c.is_active = 1
        """
        params = []
        if search:
            sql += " AND (c.customer_name LIKE ? OR c.phone LIKE ? OR c.village LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like, like])
        sql += " ORDER BY c.customer_name ASC"
        return db.execute(sql, params).fetchall()

    @staticmethod
    def get_by_id(customer_id):
        db = get_db()
        return db.execute(
            """SELECT c.*,
                      COALESCE((SELECT SUM(s.total_amount) FROM sales s WHERE s.customer_id = c.customer_id), 0) AS total_purchases,
                      COALESCE((SELECT SUM(s.total_amount - s.paid_amount) FROM sales s WHERE s.customer_id = c.customer_id), 0) AS pending_balance
               FROM customers c
               WHERE c.customer_id = ?""",
            (customer_id,),
        ).fetchone()

    @staticmethod
    def get_udhar_customers():
        db = get_db()
        return db.execute(
            """SELECT c.*,
                      COALESCE(SUM(s.total_amount), 0) AS total_purchases,
                      COALESCE(SUM(s.paid_amount), 0) AS total_paid,
                      COALESCE(SUM(s.total_amount - s.paid_amount), 0) AS pending_balance
               FROM customers c
               JOIN sales s ON s.customer_id = c.customer_id
               WHERE c.is_active = 1
               GROUP BY c.customer_id
               HAVING pending_balance > 0
               ORDER BY pending_balance DESC"""
        ).fetchall()
