from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from database.db import get_db
from models.product import ProductModel
from utils import admin_required, get_shop_settings, log_activity, staff_required

inventory_bp = Blueprint("inventory", __name__, url_prefix="/inventory")


@inventory_bp.route("/")
@staff_required
def index():
    db = get_db()
    settings = get_shop_settings()
    alert_days = int(settings.get("expiry_alert_days") or 30)

    products = ProductModel.get_all()
    batches = ProductModel.get_batches()
    low_stock = ProductModel.get_low_stock()
    expiring_batches = ProductModel.get_expiring_batches(days=alert_days)
    movements = db.execute(
        """SELECT sm.*, p.product_name, p.unit, u.username
           FROM stock_movements sm
           JOIN products p ON sm.product_id = p.product_id
           LEFT JOIN users u ON sm.created_by = u.user_id
           ORDER BY sm.movement_date DESC, sm.movement_id DESC
           LIMIT 100"""
    ).fetchall()

    return render_template(
        "inventory/index.html",
        products=products,
        batches=batches,
        low_stock=low_stock,
        expiring_batches=expiring_batches,
        movements=movements,
        today_str=date.today().isoformat(),
        alert_days=alert_days,
    )


@inventory_bp.route("/adjust", methods=["POST"])
@admin_required
def adjust():
    db = get_db()
    product_id = request.form.get("product_id", type=int)
    adjustment_qty = request.form.get("adjustment_qty", type=int)
    remarks = request.form.get("remarks", "").strip() or "Physical stock verification"

    if not product_id or adjustment_qty is None or adjustment_qty == 0:
        flash("Please select a product and enter a non-zero adjustment quantity.", "danger")
        return redirect(url_for("inventory.index"))

    product = db.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("inventory.index"))

    new_qty = product["quantity"] + adjustment_qty
    if new_qty < 0:
        flash("Stock cannot be adjusted below zero.", "danger")
        return redirect(url_for("inventory.index"))

    try:
        db.execute("UPDATE products SET quantity = ? WHERE product_id = ?", (new_qty, product_id))
        db.execute(
            """INSERT INTO stock_movements
               (product_id, movement_type, quantity, remarks, created_by)
               VALUES (?, 'ADJUSTMENT', ?, ?, ?)""",
            (product_id, adjustment_qty, remarks, session.get("user_id")),
        )
        db.commit()
        log_activity("STOCK_ADJUSTMENT", f"Adjusted {product['product_name']} by {adjustment_qty}")
        flash(f"Stock adjusted for {product['product_name']}. New stock: {new_qty}.", "success")
    except Exception as exc:
        db.rollback()
        flash(f"Failed to adjust stock: {exc}", "danger")

    return redirect(url_for("inventory.index"))
