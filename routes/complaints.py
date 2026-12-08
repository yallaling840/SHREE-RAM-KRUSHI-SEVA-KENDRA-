from datetime import datetime
from flask import Blueprint, flash, redirect, render_template, request, url_for
from database.db import get_db
from utils import log_activity, staff_required

complaints_bp = Blueprint("complaints", __name__, url_prefix="/complaints")


@complaints_bp.route("/")
@staff_required
def index():
    db = get_db()
    status_filter = request.args.get("status", "All")
    sql = """
        SELECT cp.*, c.customer_name, c.phone, c.village
        FROM complaints cp
        JOIN customers c ON cp.customer_id = c.customer_id
        WHERE 1=1
    """
    params = []
    if status_filter in ("Open", "In Progress", "Resolved"):
        sql += " AND cp.status = ?"
        params.append(status_filter)
    sql += " ORDER BY CASE cp.status WHEN 'Open' THEN 1 WHEN 'In Progress' THEN 2 ELSE 3 END, cp.created_at DESC"

    complaints = db.execute(sql, params).fetchall()
    return render_template("complaints/index.html", complaints=complaints, status_filter=status_filter)


@complaints_bp.route("/reply/<int:complaint_id>", methods=["POST"])
@staff_required
def reply(complaint_id):
    db = get_db()
    status = request.form.get("status", "In Progress")
    admin_reply = request.form.get("admin_reply", "").strip()

    if status not in ("Open", "In Progress", "Resolved"):
        status = "In Progress"

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        """UPDATE complaints
           SET status = ?, admin_reply = ?, updated_at = ?
           WHERE complaint_id = ?""",
        (status, admin_reply, now_str, complaint_id),
    )
    db.commit()
    log_activity("REPLY_COMPLAINT", f"Updated complaint #{complaint_id} to {status}")
    flash(f"Complaint #{complaint_id} updated ({status}).", "success")
    return redirect(url_for("complaints.index"))
