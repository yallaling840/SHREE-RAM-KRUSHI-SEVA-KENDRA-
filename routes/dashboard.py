from datetime import date, timedelta
from flask import Blueprint, render_template
from database.db import get_db
from models.product import ProductModel
from utils import get_shop_settings, staff_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@staff_required
def index():
    db = get_db()
    today = date.today()
    today_str = today.isoformat()
    month_prefix = today.strftime("%Y-%m")
    settings = get_shop_settings()
    alert_days = int(settings.get("expiry_alert_days") or 30)

    total_products = db.execute("SELECT COUNT(*) AS cnt FROM products WHERE is_active = 1").fetchone()["cnt"]
    total_customers = db.execute("SELECT COUNT(*) AS cnt FROM customers WHERE is_active = 1").fetchone()["cnt"]
    total_suppliers = db.execute("SELECT COUNT(*) AS cnt FROM suppliers WHERE is_active = 1").fetchone()["cnt"]
    available_stock = db.execute("SELECT COALESCE(SUM(quantity), 0) AS total FROM products WHERE is_active = 1").fetchone()["total"]

    today_sales = db.execute(
        "SELECT COALESCE(SUM(total_amount), 0) AS total FROM sales WHERE DATE(sale_date) = ?",
        (today_str,),
    ).fetchone()["total"]

    monthly_sales = db.execute(
        "SELECT COALESCE(SUM(total_amount), 0) AS total FROM sales WHERE strftime('%Y-%m', sale_date) = ?"
        if db._db_type == "sqlite"
        else "SELECT COALESCE(SUM(total_amount), 0) AS total FROM sales WHERE DATE_FORMAT(sale_date, '%Y-%m') = ?",
        (month_prefix,),
    ).fetchone()["total"]

    total_purchases = db.execute("SELECT COALESCE(SUM(total_amount), 0) AS total FROM purchases").fetchone()["total"]
    pending_payments = db.execute(
        "SELECT COALESCE(SUM(total_amount - paid_amount), 0) AS total FROM sales WHERE total_amount > paid_amount"
    ).fetchone()["total"]

    low_stock_items = ProductModel.get_low_stock()
    expiring_batches = ProductModel.get_expiring_batches(days=alert_days)

    recent_sales = db.execute(
        """SELECT s.*, c.customer_name
           FROM sales s
           JOIN customers c ON s.customer_id = c.customer_id
           ORDER BY s.sale_date DESC, s.sale_id DESC
           LIMIT 6"""
    ).fetchall()

    recent_purchases = db.execute(
        """SELECT p.*, sup.supplier_name
           FROM purchases p
           JOIN suppliers sup ON p.supplier_id = sup.supplier_id
           ORDER BY p.purchase_date DESC, p.purchase_id DESC
           LIMIT 5"""
    ).fetchall()

    # Last 7 days sales for chart
    chart_labels = []
    chart_values = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        d_str = d.isoformat()
        row = db.execute(
            "SELECT COALESCE(SUM(total_amount), 0) AS total FROM sales WHERE DATE(sale_date) = ?",
            (d_str,),
        ).fetchone()
        chart_labels.append(d.strftime("%d %b"))
        chart_values.append(float(row["total"] or 0))

    return render_template(
        "dashboard.html",
        stats={
            "total_products": total_products,
            "total_customers": total_customers,
            "total_suppliers": total_suppliers,
            "available_stock": available_stock,
            "today_sales": today_sales,
            "monthly_sales": monthly_sales,
            "total_purchases": total_purchases,
            "pending_payments": pending_payments,
            "low_stock_count": len(low_stock_items),
            "expiring_count": len(expiring_batches),
        },
        low_stock_items=low_stock_items[:6],
        expiring_batches=expiring_batches[:6],
        recent_sales=recent_sales,
        recent_purchases=recent_purchases,
        chart_labels=chart_labels,
        chart_values=chart_values,
        today_str=today_str,
    )
