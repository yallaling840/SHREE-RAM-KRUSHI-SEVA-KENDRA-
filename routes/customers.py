from flask import Blueprint, flash, redirect, render_template, request, url_for
from database.db import get_db
from models.customer import CustomerModel
from utils import admin_required, log_activity, staff_required

customers_bp = Blueprint("customers", __name__, url_prefix="/customers")


@customers_bp.route("/")
@staff_required
def index():
    search = request.args.get("search", "").strip()
    customers = CustomerModel.get_all(search=search)
    return render_template("customers/index.html", customers=customers, search=search)


@customers_bp.route("/add", methods=["POST"])
@staff_required
def add():
    customer_name = request.form.get("customer_name", "").strip()
    phone = request.form.get("phone", "").strip()
    village = request.form.get("village", "").strip()
    address = request.form.get("address", "").strip()
    email = request.form.get("email", "").strip()

    if not customer_name or not phone:
        flash("Farmer / Customer name and mobile number are required.", "danger")
        return redirect(url_for("customers.index"))

    db = get_db()
    db.execute(
        """INSERT INTO customers (customer_name, phone, village, address, email)
           VALUES (?, ?, ?, ?, ?)""",
        (customer_name, phone, village, address, email),
    )
    db.commit()
    log_activity("ADD_CUSTOMER", f"Added customer {customer_name}")
    flash(f"Customer '{customer_name}' added successfully.", "success")
    return redirect(url_for("customers.index"))


@customers_bp.route("/edit/<int:customer_id>", methods=["POST"])
@staff_required
def edit(customer_id):
    customer_name = request.form.get("customer_name", "").strip()
    phone = request.form.get("phone", "").strip()
    village = request.form.get("village", "").strip()
    address = request.form.get("address", "").strip()
    email = request.form.get("email", "").strip()

    if not customer_name or not phone:
        flash("Customer name and mobile number are required.", "danger")
        return redirect(url_for("customers.index"))

    db = get_db()
    db.execute(
        """UPDATE customers
           SET customer_name = ?, phone = ?, village = ?, address = ?, email = ?
           WHERE customer_id = ?""",
        (customer_name, phone, village, address, email, customer_id),
    )
    db.commit()
    log_activity("EDIT_CUSTOMER", f"Updated customer ID {customer_id}")
    flash("Customer updated successfully.", "success")
    return redirect(url_for("customers.index"))


@customers_bp.route("/view/<int:customer_id>")
@staff_required
def view(customer_id):
    db = get_db()
    customer = CustomerModel.get_by_id(customer_id)
    if not customer:
        flash("Customer not found.", "danger")
        return redirect(url_for("customers.index"))
    sales = db.execute(
        "SELECT * FROM sales WHERE customer_id = ? ORDER BY sale_date DESC",
        (customer_id,),
    ).fetchall()
    payments = db.execute(
        """SELECT p.*, s.invoice_number
           FROM payments p
           JOIN sales s ON p.sale_id = s.sale_id
           WHERE p.customer_id = ?
           ORDER BY p.payment_date DESC""",
        (customer_id,),
    ).fetchall()
    return render_template("customers/view.html", customer=customer, sales=sales, payments=payments)


@customers_bp.route("/delete/<int:customer_id>", methods=["POST"])
@admin_required
def delete(customer_id):
    db = get_db()
    db.execute("UPDATE customers SET is_active = 0 WHERE customer_id = ?", (customer_id,))
    db.commit()
    log_activity("DELETE_CUSTOMER", f"Deactivated customer ID {customer_id}")
    flash("Customer deactivated.", "info")
    return redirect(url_for("customers.index"))
