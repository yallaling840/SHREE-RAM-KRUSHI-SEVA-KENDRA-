from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash
from database.db import get_db
from models.user import UserModel
from utils import log_activity, login_required

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        if session.get("role") == "farmer":
            return redirect(url_for("farmer.dashboard"))
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Please enter both username and password.", "danger")
            return render_template("login.html")

        user = UserModel.get_by_username(username)
        if user and UserModel.verify_password(user, password):
            session.clear()
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            session["customer_id"] = user.get("customer_id")
            log_activity("LOGIN", f"User {username} ({user['role']}) logged in")
            flash(f"Welcome back, {user['full_name']}!", "success")
            if user["role"] == "farmer":
                return redirect(url_for("farmer.dashboard"))
            return redirect(url_for("dashboard.index"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("farmer.dashboard") if session.get("role") == "farmer" else url_for("dashboard.index"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        village = request.form.get("village", "").strip()
        address = request.form.get("address", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not full_name or not phone or not username or len(password) < 6:
            flash("Full name, mobile, username, and password (min 6 chars) are required.", "danger")
            return render_template("register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html")

        db = get_db()
        if db.execute("SELECT user_id FROM users WHERE username = ?", (username,)).fetchone():
            flash("That username is already taken.", "warning")
            return render_template("register.html")

        try:
            cur = db.execute(
                "INSERT INTO customers (customer_name, phone, village, address) VALUES (?, ?, ?, ?)",
                (full_name, phone, village, address),
            )
            customer_id = cur.lastrowid
            db.execute(
                """INSERT INTO users (username, full_name, password, role, customer_id, phone)
                   VALUES (?, ?, ?, 'farmer', ?, ?)""",
                (username, full_name, generate_password_hash(password), customer_id, phone),
            )
            db.commit()
            flash("Farmer account registered! You can now sign in.", "success")
            return redirect(url_for("auth.login"))
        except Exception as exc:
            db.rollback()
            flash(f"Registration failed: {exc}", "danger")

    return render_template("register.html")


@auth_bp.route("/logout")
def logout():
    if "username" in session:
        log_activity("LOGOUT", f"User {session.get('username')} logged out")
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/change-password", methods=["POST"])
@login_required
def change_password():
    current_pw = request.form.get("current_password", "")
    new_pw = request.form.get("new_password", "")
    confirm_pw = request.form.get("confirm_password", "")

    user = UserModel.get_by_id(session["user_id"])
    if not UserModel.verify_password(user, current_pw):
        flash("Current password is incorrect.", "danger")
        return redirect(url_for("settings.index"))

    if len(new_pw) < 6:
        flash("New password must be at least 6 characters.", "warning")
        return redirect(url_for("settings.index"))

    if new_pw != confirm_pw:
        flash("New password and confirmation do not match.", "danger")
        return redirect(url_for("settings.index"))

    UserModel.update_password(session["user_id"], new_pw)
    log_activity("CHANGE_PASSWORD", "User changed password")
    flash("Password updated successfully.", "success")
    return redirect(url_for("settings.index"))
