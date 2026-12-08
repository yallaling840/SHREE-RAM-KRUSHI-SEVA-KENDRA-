from flask import Blueprint, flash, redirect, render_template, request, url_for
from database.db import get_db
from models.user import UserModel
from utils import admin_required, get_shop_settings, log_activity, staff_required, to_decimal

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.route("/", methods=["GET", "POST"])
@staff_required
def index():
    db = get_db()
    if request.method == "POST":
        shop_name = request.form.get("shop_name", "").strip()
        tagline = request.form.get("tagline", "").strip()
        address = request.form.get("address", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        gst_number = request.form.get("gst_number", "").strip()
        invoice_prefix = request.form.get("invoice_prefix", "SDK").strip() or "SDK"
        default_gst_rate = to_decimal(request.form.get("default_gst_rate", "5.00"))
        expiry_alert_days = request.form.get("expiry_alert_days", type=int, default=30)

        existing = db.execute("SELECT setting_id FROM shop_settings LIMIT 1").fetchone()
        if existing:
            db.execute(
                """UPDATE shop_settings
                   SET shop_name = ?, tagline = ?, address = ?, phone = ?, email = ?,
                       gst_number = ?, invoice_prefix = ?, default_gst_rate = ?, expiry_alert_days = ?
                   WHERE setting_id = ?""",
                (
                    shop_name,
                    tagline,
                    address,
                    phone,
                    email,
                    gst_number,
                    invoice_prefix,
                    float(default_gst_rate),
                    expiry_alert_days,
                    existing["setting_id"],
                ),
            )
        else:
            db.execute(
                """INSERT INTO shop_settings
                   (shop_name, tagline, address, phone, email, gst_number, invoice_prefix, default_gst_rate, expiry_alert_days)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    shop_name,
                    tagline,
                    address,
                    phone,
                    email,
                    gst_number,
                    invoice_prefix,
                    float(default_gst_rate),
                    expiry_alert_days,
                ),
            )
        db.commit()
        log_activity("UPDATE_SETTINGS", "Updated shop profile and invoice settings")
        flash("Shop settings updated successfully.", "success")
        return redirect(url_for("settings.index"))

    settings = get_shop_settings()
    users = UserModel.get_all()
    return render_template("settings/index.html", settings=settings, users=users)


@settings_bp.route("/users/add", methods=["POST"])
@admin_required
def add_user():
    username = request.form.get("username", "").strip()
    full_name = request.form.get("full_name", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "staff")
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()

    if not username or not full_name or len(password) < 6:
        flash("Username, full name, and password (min 6 chars) are required.", "danger")
        return redirect(url_for("settings.index"))

    db = get_db()
    if db.execute("SELECT user_id FROM users WHERE username = ?", (username,)).fetchone():
        flash("Username already exists.", "warning")
        return redirect(url_for("settings.index"))

    UserModel.create(username, full_name, password, role=role, email=email, phone=phone)
    log_activity("ADD_USER", f"Created user {username} ({role})")
    flash(f"User '{username}' created successfully.", "success")
    return redirect(url_for("settings.index"))


@settings_bp.route("/users/toggle/<int:user_id>", methods=["POST"])
@admin_required
def toggle_user(user_id):
    UserModel.toggle_status(user_id)
    log_activity("TOGGLE_USER", f"Toggled status for user ID {user_id}")
    flash("User account status updated.", "info")
    return redirect(url_for("settings.index"))
