from datetime import date
from decimal import Decimal
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from database.db import get_db
from utils import admin_required, log_activity, staff_required, to_decimal

expenses_bp = Blueprint("expenses", __name__, url_prefix="/expenses")


@expenses_bp.route("/")
@staff_required
def index():
    db = get_db()
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")

    sql = "SELECT * FROM expenses WHERE 1=1"
    params = []
    if start_date:
        sql += " AND expense_date >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND expense_date <= ?"
        params.append(end_date)
    sql += " ORDER BY expense_date DESC, expense_id DESC"

    expenses = db.execute(sql, params).fetchall()
    total_expenses = sum((float(e["amount"]) for e in expenses), 0.0)
    return render_template(
        "expenses/index.html",
        expenses=expenses,
        total_expenses=total_expenses,
        start_date=start_date,
        end_date=end_date,
        today_str=date.today().isoformat(),
    )


@expenses_bp.route("/add", methods=["POST"])
@staff_required
def add():
    expense_name = request.form.get("expense_name", "").strip()
    category = request.form.get("category", "General").strip()
    amount = to_decimal(request.form.get("amount"))
    expense_date = request.form.get("expense_date") or date.today().isoformat()
    description = request.form.get("description", "").strip()

    if not expense_name or amount <= Decimal("0.00"):
        flash("Expense name and positive amount are required.", "danger")
        return redirect(url_for("expenses.index"))

    db = get_db()
    db.execute(
        """INSERT INTO expenses (expense_name, category, amount, expense_date, description, created_by)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (expense_name, category, float(amount), expense_date, description, session.get("user_id")),
    )
    db.commit()
    log_activity("ADD_EXPENSE", f"Added expense {expense_name} (₹{amount})")
    flash("Expense recorded successfully.", "success")
    return redirect(url_for("expenses.index"))


@expenses_bp.route("/edit/<int:expense_id>", methods=["POST"])
@admin_required
def edit(expense_id):
    expense_name = request.form.get("expense_name", "").strip()
    category = request.form.get("category", "General").strip()
    amount = to_decimal(request.form.get("amount"))
    expense_date = request.form.get("expense_date") or date.today().isoformat()
    description = request.form.get("description", "").strip()

    if not expense_name or amount <= Decimal("0.00"):
        flash("Expense name and positive amount are required.", "danger")
        return redirect(url_for("expenses.index"))

    db = get_db()
    db.execute(
        """UPDATE expenses
           SET expense_name = ?, category = ?, amount = ?, expense_date = ?, description = ?
           WHERE expense_id = ?""",
        (expense_name, category, float(amount), expense_date, description, expense_id),
    )
    db.commit()
    log_activity("EDIT_EXPENSE", f"Updated expense ID {expense_id}")
    flash("Expense updated successfully.", "success")
    return redirect(url_for("expenses.index"))


@expenses_bp.route("/delete/<int:expense_id>", methods=["POST"])
@admin_required
def delete(expense_id):
    db = get_db()
    db.execute("DELETE FROM expenses WHERE expense_id = ?", (expense_id,))
    db.commit()
    log_activity("DELETE_EXPENSE", f"Deleted expense ID {expense_id}")
    flash("Expense deleted.", "info")
    return redirect(url_for("expenses.index"))
