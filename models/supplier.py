from database.db import get_db


class SupplierModel:
    @staticmethod
    def get_all(search=""):
        db = get_db()
        sql = """
            SELECT s.*,
                   COALESCE((SELECT SUM(p.total_amount) FROM purchases p WHERE p.supplier_id = s.supplier_id), 0) AS total_purchased,
                   COALESCE((SELECT SUM(p.total_amount - p.paid_amount) FROM purchases p WHERE p.supplier_id = s.supplier_id), 0) AS pending_payment
            FROM suppliers s
            WHERE s.is_active = 1
        """
        params = []
        if search:
            sql += " AND (s.supplier_name LIKE ? OR s.company_name LIKE ? OR s.phone LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like, like])
        sql += " ORDER BY s.supplier_name ASC"
        return db.execute(sql, params).fetchall()

    @staticmethod
    def get_by_id(supplier_id):
        db = get_db()
        return db.execute(
            """SELECT s.*,
                      COALESCE((SELECT SUM(p.total_amount) FROM purchases p WHERE p.supplier_id = s.supplier_id), 0) AS total_purchased,
                      COALESCE((SELECT SUM(p.total_amount - p.paid_amount) FROM purchases p WHERE p.supplier_id = s.supplier_id), 0) AS pending_payment
               FROM suppliers s
               WHERE s.supplier_id = ?""",
            (supplier_id,),
        ).fetchone()
