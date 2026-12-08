from flask import Blueprint, flash, redirect, render_template, request, url_for
from database.db import get_db
from utils import admin_required, log_activity, staff_required

categories_bp = Blueprint("categories", __name__, url_prefix="/categories")


@categories_bp.route("/")
@staff_required
def index():
    db = get_db()
    search = request.args.get("search", "").strip()
    sql = """
        SELECT c.*, COUNT(p.product_id) AS product_count
        FROM categories c
        LEFT JOIN products p ON p.category_id = c.category_id AND p.is_active = 1
        WHERE c.is_active = 1
    """
    params = []
    if search:
        sql += " AND (c.category_name LIKE ? OR c.description LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    sql += " GROUP BY c.category_id ORDER BY c.category_name ASC"
    categories = db.execute(sql, params).fetchall()
    return render_template("categories/index.html", categories=categories, search=search)


@categories_bp.route("/add", methods=["POST"])
@admin_required
def add():
    name = request.form.get("category_name", "").strip()
    description = request.form.get("description", "").strip()
    if not name:
        flash("Category name is required.", "danger")
        return redirect(url_for("categories.index"))

    db = get_db()
    dup = db.execute("SELECT category_id FROM categories WHERE category_name = ?", (name,)).fetchone()
    if dup:
        flash("A category with that name already exists.", "warning")
        return redirect(url_for("categories.index"))

    db.execute("INSERT INTO categories (category_name, description) VALUES (?, ?)", (name, description))
    db.commit()
    log_activity("ADD_CATEGORY", f"Added category {name}")
    flash(f"Category '{name}' added successfully.", "success")
    return redirect(url_for("categories.index"))


@categories_bp.route("/edit/<int:category_id>", methods=["POST"])
@admin_required
def edit(category_id):
    name = request.form.get("category_name", "").strip()
    description = request.form.get("description", "").strip()
    if not name:
        flash("Category name is required.", "danger")
        return redirect(url_for("categories.index"))

    db = get_db()
    db.execute(
        "UPDATE categories SET category_name = ?, description = ? WHERE category_id = ?",
        (name, description, category_id),
    )
    db.commit()
    log_activity("EDIT_CATEGORY", f"Updated category ID {category_id}")
    flash("Category updated successfully.", "success")
    return redirect(url_for("categories.index"))


@categories_bp.route("/delete/<int:category_id>", methods=["POST"])
@admin_required
def delete(category_id):
    db = get_db()
    in_use = db.execute(
        "SELECT COUNT(*) AS cnt FROM products WHERE category_id = ? AND is_active = 1", (category_id,)
    ).fetchone()["cnt"]
    if in_use > 0:
        flash("Cannot delete category with active products. Move or deactivate products first.", "warning")
        return redirect(url_for("categories.index"))

    db.execute("UPDATE categories SET is_active = 0 WHERE category_id = ?", (category_id,))
    db.commit()
    log_activity("DELETE_CATEGORY", f"Deactivated category ID {category_id}")
    flash("Category removed successfully.", "info")
    return redirect(url_for("categories.index"))
