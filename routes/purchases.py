import json
from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from database.db import get_db
from models.product import ProductModel
from models.purchase import PurchaseModel
from models.supplier import SupplierModel
from utils import admin_required, log_activity, staff_required

purchases_bp = Blueprint("purchases", __name__, url_prefix="/purchases")


@purchases_bp.route("/")
@staff_required
def index():
    search = request.args.get("search", "").strip()
    purchases = PurchaseModel.get_all(search=search)
    return render_template("purchases/index.html", purchases=purchases, search=search)


@purchases_bp.route("/add", methods=["GET", "POST"])
@admin_required
def add():
    suppliers = SupplierModel.get_all()
    products = ProductModel.get_all()

    if request.method == "POST":
        supplier_id = request.form.get("supplier_id", type=int)
        invoice_number = request.form.get("invoice_number", "").strip()
        purchase_date = request.form.get("purchase_date") or date.today().isoformat()
        paid_amount = request.form.get("paid_amount", "")
        notes = request.form.get("notes", "").strip()
        items_json = request.form.get("items_json", "[]")

        try:
            items = json.loads(items_json)
            if not supplier_id or not invoice_number:
                raise ValueError("Supplier and invoice number are required.")
            purchase_id = PurchaseModel.create_purchase(
                supplier_id=supplier_id,
                invoice_number=invoice_number,
                purchase_date=purchase_date,
                items=items,
                paid_amount=paid_amount,
                notes=notes,
                user_id=session.get("user_id"),
            )
            log_activity("ADD_PURCHASE", f"Recorded purchase {invoice_number}")
            flash("Purchase recorded and stock updated successfully!", "success")
            return redirect(url_for("purchases.view", purchase_id=purchase_id))
        except Exception as exc:
            flash(f"Error recording purchase: {exc}", "danger")

    return render_template(
        "purchases/add.html",
        suppliers=suppliers,
        products=products,
        today_str=date.today().isoformat(),
    )


@purchases_bp.route("/view/<int:purchase_id>")
@staff_required
def view(purchase_id):
    purchase, items = PurchaseModel.get_by_id(purchase_id)
    if not purchase:
        flash("Purchase record not found.", "danger")
        return redirect(url_for("purchases.index"))
    return render_template("purchases/view.html", purchase=purchase, items=items)


@purchases_bp.route("/return/<int:purchase_id>", methods=["POST"])
@admin_required
def return_item(purchase_id):
    db = get_db()
    product_id = request.form.get("product_id", type=int)
    qty = request.form.get("quantity", type=int)
    reason = request.form.get("reason", "").strip() or "Purchase return to supplier"

    if not product_id or not qty or qty <= 0:
        flash("Invalid return quantity.", "danger")
        return redirect(url_for("purchases.view", purchase_id=purchase_id))

    prod = db.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()
    if not prod or prod["quantity"] < qty:
        flash("Insufficient stock to process purchase return.", "danger")
        return redirect(url_for("purchases.view", purchase_id=purchase_id))

    try:
        amount = float(prod["purchase_price"]) * qty
        db.execute("UPDATE products SET quantity = quantity - ? WHERE product_id = ?", (qty, product_id))
        db.execute(
            """INSERT INTO returns (return_type, reference_id, product_id, quantity, amount, reason, created_by)
               VALUES ('PURCHASE', ?, ?, ?, ?, ?, ?)""",
            (purchase_id, product_id, qty, amount, reason, session.get("user_id")),
        )
        db.execute(
            """INSERT INTO stock_movements (product_id, movement_type, quantity, reference_id, remarks, created_by)
               VALUES (?, 'PURCHASE_RETURN', ?, ?, ?, ?)""",
            (product_id, -qty, purchase_id, reason, session.get("user_id")),
        )
        db.commit()
        log_activity("PURCHASE_RETURN", f"Returned {qty} of {prod['product_name']} from purchase #{purchase_id}")
        flash("Purchase return recorded and stock deducted.", "success")
    except Exception as exc:
        db.rollback()
        flash(f"Failed to process return: {exc}", "danger")

    return redirect(url_for("purchases.view", purchase_id=purchase_id))
