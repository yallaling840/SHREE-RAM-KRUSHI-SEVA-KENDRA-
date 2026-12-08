from flask import Blueprint, flash, redirect, render_template, request, url_for
from database.db import get_db
from models.supplier import SupplierModel
from utils import admin_required, log_activity, staff_required

suppliers_bp = Blueprint("suppliers", __name__, url_prefix="/suppliers")


@suppliers_bp.route("/")
@staff_required
def index():
    search = request.args.get("search", "").strip()
    suppliers = SupplierModel.get_all(search=search)
    return render_template("suppliers/index.html", suppliers=suppliers, search=search)


@suppliers_bp.route("/add", methods=["POST"])
@admin_required
def add():
    supplier_name = request.form.get("supplier_name", "").strip()
    company_name = request.form.get("company_name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()
    gst_number = request.form.get("gst_number", "").strip()

    if not supplier_name or not phone:
        flash("Supplier name and phone number are required.", "danger")
        return redirect(url_for("suppliers.index"))

    db = get_db()
    db.execute(
        """INSERT INTO suppliers (supplier_name, company_name, phone, email, address, gst_number)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (supplier_name, company_name, phone, email, address, gst_number),
    )
    db.commit()
    log_activity("ADD_SUPPLIER", f"Added supplier {supplier_name}")
    flash(f"Supplier '{supplier_name}' added successfully.", "success")
    return redirect(url_for("suppliers.index"))


@suppliers_bp.route("/edit/<int:supplier_id>", methods=["POST"])
@admin_required
def edit(supplier_id):
    supplier_name = request.form.get("supplier_name", "").strip()
    company_name = request.form.get("company_name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()
    gst_number = request.form.get("gst_number", "").strip()

    if not supplier_name or not phone:
        flash("Supplier name and phone number are required.", "danger")
        return redirect(url_for("suppliers.index"))

    db = get_db()
    db.execute(
        """UPDATE suppliers
           SET supplier_name = ?, company_name = ?, phone = ?, email = ?, address = ?, gst_number = ?
           WHERE supplier_id = ?""",
        (supplier_name, company_name, phone, email, address, gst_number, supplier_id),
    )
    db.commit()
    log_activity("EDIT_SUPPLIER", f"Updated supplier ID {supplier_id}")
    flash("Supplier updated successfully.", "success")
    return redirect(url_for("suppliers.index"))


@suppliers_bp.route("/view/<int:supplier_id>")
@staff_required
def view(supplier_id):
    db = get_db()
    supplier = SupplierModel.get_by_id(supplier_id)
    if not supplier:
        flash("Supplier not found.", "danger")
        return redirect(url_for("suppliers.index"))
    purchases = db.execute(
        "SELECT * FROM purchases WHERE supplier_id = ? ORDER BY purchase_date DESC",
        (supplier_id,),
    ).fetchall()
    return render_template("suppliers/view.html", supplier=supplier, purchases=purchases)


@suppliers_bp.route("/delete/<int:supplier_id>", methods=["POST"])
@admin_required
def delete(supplier_id):
    db = get_db()
    db.execute("UPDATE suppliers SET is_active = 0 WHERE supplier_id = ?", (supplier_id,))
    db.commit()
    log_activity("DELETE_SUPPLIER", f"Deactivated supplier ID {supplier_id}")
    flash("Supplier deactivated.", "info")
    return redirect(url_for("suppliers.index"))
