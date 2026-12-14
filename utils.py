from decimal import Decimal, ROUND_HALF_UP
from functools import wraps
from flask import flash, redirect, session, url_for
from database.db import get_db


def to_decimal(val, default="0.00"):
    if val is None or val == "":
        return Decimal(default)
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access the system.", "warning")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)

    return decorated


def staff_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access the system.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") not in ("admin", "staff"):
            flash("This section is for shop staff and administrators only.", "warning")
            return redirect(url_for("farmer.dashboard"))
        return f(*args, **kwargs)

    return decorated


def farmer_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your Farmer Portal.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") != "farmer":
            return redirect(url_for("dashboard.index"))
        return f(*args, **kwargs)

    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access the system.", "warning")
            return redirect(url_for("auth.login"))
        if session.get("role") != "admin":
            flash("Access denied. Administrator privileges required.", "danger")
            return redirect(url_for("dashboard.index"))
        return f(*args, **kwargs)

    return decorated


def log_activity(action, details=""):
    try:
        db = get_db()
        db.execute(
            "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
            (session.get("user_id"), action, details),
        )
        db.commit()
    except Exception:
        pass


def get_shop_settings():
    db = get_db()
    row = db.execute("SELECT * FROM shop_settings ORDER BY setting_id ASC LIMIT 1").fetchone()
    if not row:
        return {
            "shop_name": "SHREE RAM KRUSHI SEVA KENDRA",
            "tagline": "Quality Seeds, Fertilizers & Crop Protection",
            "address": "Beeralingeshwar Near Temple, Kanameshwar - 585325, Tq: Yadrami, Dist: Kalaburgi",
            "phone": "+91 9880582197",
            "email": "contact@daneshwariagro.in",
            "gst_number": "",
            "invoice_prefix": "SDK",
            "default_gst_rate": 5.00,
            "expiry_alert_days": 30,
        }
    return row


def get_next_invoice_number():
    db = get_db()
    settings = get_shop_settings()
    prefix = settings.get("invoice_prefix") or "SDK"
    last = db.execute("SELECT sale_id FROM sales ORDER BY sale_id DESC LIMIT 1").fetchone()
    next_num = (last["sale_id"] + 1) if last else 1
    while True:
        candidate = f"{prefix}-{next_num:03d}"
        exists = db.execute(
            "SELECT sale_id FROM sales WHERE invoice_number = ?", (candidate,)
        ).fetchone()
        if not exists:
            return candidate
        next_num += 1
