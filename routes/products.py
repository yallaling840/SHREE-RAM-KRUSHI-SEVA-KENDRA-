import os
import time
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename
from database.db import get_db
from models.product import ProductModel
from utils import admin_required, log_activity, staff_required, to_decimal

products_bp = Blueprint("products", __name__, url_prefix="/products")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}


def _save_product_image(file_storage):
    if not file_storage or not file_storage.filename:
        return None
    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return None
    safe_name = f"{int(time.time())}_{secure_filename(file_storage.filename)}"
    upload_dir = os.path.join(current_app.root_path, "static", "images", "products")
    os.makedirs(upload_dir, exist_ok=True)
    file_storage.save(os.path.join(upload_dir, safe_name))
    return f"images/products/{safe_name}"


@products_bp.route("/")
@staff_required
def index():
    db = get_db()
    search = request.args.get("search", "").strip()
    category_id = request.args.get("category_id", type=int)
    products = ProductModel.get_all(search=search, category_id=category_id)
    categories = db.execute("SELECT * FROM categories WHERE is_active = 1 ORDER BY category_name ASC").fetchall()

    grouped_products = {}
    for p in products:
        grouped_products.setdefault(p["category_name"], []).append(p)

    return render_template(
        "products/index.html",
        products=products,
        grouped_products=grouped_products,
        categories=categories,
        search=search,
        selected_category=category_id,
    )


@products_bp.route("/add", methods=["GET", "POST"])
@admin_required
def add():
    db = get_db()
    categories = db.execute("SELECT * FROM categories WHERE is_active = 1 ORDER BY category_name ASC").fetchall()

    if request.method == "POST":
        product_name = request.form.get("product_name", "").strip()
        category_id = request.form.get("category_id", type=int)
        company_name = request.form.get("company_name", "").strip()
        description = request.form.get("description", "").strip()
        purchase_price = to_decimal(request.form.get("purchase_price"))
        selling_price = to_decimal(request.form.get("selling_price"))
        gst_rate = to_decimal(request.form.get("gst_rate", "0"))
        quantity = request.form.get("quantity", type=int, default=0)
        unit = request.form.get("unit", "Bags").strip()
        min_stock = request.form.get("min_stock", type=int, default=10)
        batch_number = request.form.get("batch_number", "").strip() or "OPENING-01"
        mfg_date = request.form.get("mfg_date") or None
        expiry_date = request.form.get("expiry_date") or None
        image_path = _save_product_image(request.files.get("image")) or "images/products/default_product.png"

        if not product_name or not category_id:
            flash("Product name and category are required.", "danger")
            return render_template("products/form.html", categories=categories, product=None)

        if quantity < 0 or purchase_price < 0 or selling_price < 0:
            flash("Prices and quantity cannot be negative.", "danger")
            return render_template("products/form.html", categories=categories, product=None)

        cur = db.execute(
            """INSERT INTO products
               (category_id, product_name, company_name, description, purchase_price, selling_price, gst_rate, quantity, unit, min_stock, image_path)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                category_id,
                product_name,
                company_name,
                description,
                float(purchase_price),
                float(selling_price),
                float(gst_rate),
                quantity,
                unit,
                min_stock,
                image_path,
            ),
        )
        pid = cur.lastrowid

        if quantity > 0:
            bcur = db.execute(
                """INSERT INTO product_batches
                   (product_id, batch_number, mfg_date, expiry_date, quantity, purchase_price)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (pid, batch_number, mfg_date, expiry_date, quantity, float(purchase_price)),
            )
            db.execute(
                """INSERT INTO stock_movements
                   (product_id, batch_id, movement_type, quantity, remarks, created_by)
                   VALUES (?, ?, 'OPENING', ?, 'Initial stock on product creation', ?)""",
                (pid, bcur.lastrowid, quantity, None),
            )

        db.commit()
        log_activity("ADD_PRODUCT", f"Added product {product_name}")
        flash(f"Product '{product_name}' added successfully.", "success")
        return redirect(url_for("products.index"))

    return render_template("products/form.html", categories=categories, product=None)


@products_bp.route("/edit/<int:product_id>", methods=["GET", "POST"])
@admin_required
def edit(product_id):
    db = get_db()
    product = ProductModel.get_by_id(product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.index"))

    categories = db.execute("SELECT * FROM categories WHERE is_active = 1 ORDER BY category_name ASC").fetchall()

    if request.method == "POST":
        product_name = request.form.get("product_name", "").strip()
        category_id = request.form.get("category_id", type=int)
        company_name = request.form.get("company_name", "").strip()
        description = request.form.get("description", "").strip()
        purchase_price = to_decimal(request.form.get("purchase_price"))
        selling_price = to_decimal(request.form.get("selling_price"))
        gst_rate = to_decimal(request.form.get("gst_rate", "0"))
        unit = request.form.get("unit", "Bags").strip()
        min_stock = request.form.get("min_stock", type=int, default=10)
        new_image = _save_product_image(request.files.get("image"))
        image_path = new_image or product.get("image_path") or "images/products/default_product.png"

        if not product_name or not category_id:
            flash("Product name and category are required.", "danger")
            return render_template("products/form.html", categories=categories, product=product)

        db.execute(
            """UPDATE products
               SET category_id = ?, product_name = ?, company_name = ?, description = ?,
                   purchase_price = ?, selling_price = ?, gst_rate = ?, unit = ?, min_stock = ?, image_path = ?
               WHERE product_id = ?""",
            (
                category_id,
                product_name,
                company_name,
                description,
                float(purchase_price),
                float(selling_price),
                float(gst_rate),
                unit,
                min_stock,
                image_path,
                product_id,
            ),
        )
        db.commit()
        log_activity("EDIT_PRODUCT", f"Updated product {product_name} (ID {product_id})")
        flash("Product updated successfully.", "success")
        return redirect(url_for("products.index"))

    batches = ProductModel.get_batches(product_id)
    return render_template("products/form.html", categories=categories, product=product, batches=batches)


@products_bp.route("/delete/<int:product_id>", methods=["POST"])
@admin_required
def delete(product_id):
    db = get_db()
    # Soft delete so historical invoices remain intact
    db.execute("UPDATE products SET is_active = 0 WHERE product_id = ?", (product_id,))
    db.commit()
    log_activity("DEACTIVATE_PRODUCT", f"Deactivated product ID {product_id}")
    flash("Product deactivated safely (historical invoices preserved).", "info")
    return redirect(url_for("products.index"))
