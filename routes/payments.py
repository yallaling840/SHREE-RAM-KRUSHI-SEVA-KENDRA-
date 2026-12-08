from datetime import datetime
from decimal import Decimal
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from database.db import get_db
from models.customer import CustomerModel
from utils import get_shop_settings, log_activity, staff_required, to_decimal

payments_bp = Blueprint("payments", __name__, url_prefix="/payments")


@payments_bp.route("/")
@staff_required
def index():
    db = get_db()
    payments = db.execute(
        """SELECT p.*, s.invoice_number, c.customer_name, c.phone
           FROM payments p
           JOIN sales s ON p.sale_id = s.sale_id
           JOIN customers c ON p.customer_id = c.customer_id
           ORDER BY p.payment_date DESC, p.payment_id DESC"""
    ).fetchall()

    pending_sales = db.execute(
        """SELECT s.*, c.customer_name, c.phone, c.village
           FROM sales s
           JOIN customers c ON s.customer_id = c.customer_id
           WHERE s.total_amount > s.paid_amount
           ORDER BY s.sale_date ASC"""
    ).fetchall()

    udhar_customers = CustomerModel.get_udhar_customers()
    return render_template(
        "payments/index.html",
        payments=payments,
        pending_sales=pending_sales,
        udhar_customers=udhar_customers,
    )


@payments_bp.route("/record", methods=["POST"])
@staff_required
def record():
    db = get_db()
    sale_id = request.form.get("sale_id", type=int)
    amount = to_decimal(request.form.get("amount"))
    payment_method = request.form.get("payment_method", "Cash")
    reference_number = request.form.get("reference_number", "").strip()
    notes = request.form.get("notes", "").strip()

    if not sale_id or amount <= Decimal("0.00"):
        flash("Please select an invoice and enter a valid payment amount.", "danger")
        return redirect(url_for("payments.index"))

    sale = db.execute("SELECT * FROM sales WHERE sale_id = ?", (sale_id,)).fetchone()
    if not sale:
        flash("Sale invoice not found.", "danger")
        return redirect(url_for("payments.index"))

    due = to_decimal(sale["total_amount"]) - to_decimal(sale["paid_amount"])
    if amount > due:
        flash(f"Payment amount (₹{amount}) exceeds pending balance (₹{due}).", "warning")
        return redirect(url_for("payments.index"))

    new_paid = to_decimal(sale["paid_amount"]) + amount
    status = "Paid" if new_paid >= to_decimal(sale["total_amount"]) else "Partial"

    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur = db.execute(
            """INSERT INTO payments
               (sale_id, customer_id, amount, payment_method, payment_date, reference_number, notes, recorded_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                sale_id,
                sale["customer_id"],
                float(amount),
                payment_method,
                now_str,
                reference_number or f"RCPT-{sale['invoice_number']}",
                notes,
                session.get("user_id"),
            ),
        )
        db.execute(
            "UPDATE sales SET paid_amount = ?, payment_status = ? WHERE sale_id = ?",
            (float(new_paid), status, sale_id),
        )
        db.commit()
        log_activity("RECORD_PAYMENT", f"Recorded ₹{amount} for invoice {sale['invoice_number']}")
        flash(f"Payment of ₹{amount} recorded successfully.", "success")
        return redirect(url_for("payments.receipt", payment_id=cur.lastrowid))
    except Exception as exc:
        db.rollback()
        flash(f"Error recording payment: {exc}", "danger")
        return redirect(url_for("payments.index"))


@payments_bp.route("/receipt/<int:payment_id>")
@staff_required
def receipt(payment_id):
    db = get_db()
    payment = db.execute(
        """SELECT p.*, s.invoice_number, s.total_amount, s.paid_amount,
                  c.customer_name, c.phone, c.village
           FROM payments p
           JOIN sales s ON p.sale_id = s.sale_id
           JOIN customers c ON p.customer_id = c.customer_id
           WHERE p.payment_id = ?""",
        (payment_id,),
    ).fetchone()
    if not payment:
        flash("Payment receipt not found.", "danger")
        return redirect(url_for("payments.index"))
    settings = get_shop_settings()
    return render_template("payments/receipt.html", payment=payment, settings=settings)
