import io
import json
from flask import Blueprint, flash, redirect, render_template, request, send_file, session, url_for
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from database.db import get_db
from models.customer import CustomerModel
from models.product import ProductModel
from models.sale import SaleModel
from utils import get_next_invoice_number, get_shop_settings, log_activity, login_required, staff_required

sales_bp = Blueprint("sales", __name__, url_prefix="/sales")


@sales_bp.route("/")
@staff_required
def index():
    search = request.args.get("search", "").strip()
    sales = SaleModel.get_all(search=search)
    return render_template("sales/index.html", sales=sales, search=search)


@sales_bp.route("/new", methods=["GET", "POST"])
@staff_required
def new():
    customers = CustomerModel.get_all()
    products = ProductModel.get_all()
    next_invoice = get_next_invoice_number()

    if request.method == "POST":
        customer_id = request.form.get("customer_id", type=int)
        invoice_number = request.form.get("invoice_number", "").strip() or next_invoice
        discount = request.form.get("discount", "0.00")
        payment_method = request.form.get("payment_method", "Cash")
        paid_amount = request.form.get("paid_amount", "")
        notes = request.form.get("notes", "").strip()
        items_json = request.form.get("items_json", "[]")

        try:
            items = json.loads(items_json)
            if not customer_id:
                raise ValueError("Please select a customer / farmer.")
            sale_id = SaleModel.create_sale(
                customer_id=customer_id,
                invoice_number=invoice_number,
                items=items,
                discount=discount,
                payment_method=payment_method,
                paid_amount=paid_amount,
                notes=notes,
                user_id=session.get("user_id"),
            )
            log_activity("CREATE_SALE", f"Created sale invoice {invoice_number}")
            flash(f"Invoice {invoice_number} generated successfully!", "success")
            return redirect(url_for("sales.invoice", sale_id=sale_id))
        except Exception as exc:
            flash(f"Error creating sale: {exc}", "danger")

    return render_template(
        "sales/new.html",
        customers=customers,
        products=products,
        next_invoice=next_invoice,
    )


@sales_bp.route("/invoice/<int:sale_id>")
@login_required
def invoice(sale_id):
    sale, items, payments = SaleModel.get_by_id(sale_id)
    if not sale:
        flash("Invoice not found.", "danger")
        return redirect(url_for("farmer.invoices") if session.get("role") == "farmer" else url_for("sales.index"))
    if session.get("role") == "farmer" and sale["customer_id"] != session.get("customer_id"):
        flash("Access denied.", "danger")
        return redirect(url_for("farmer.invoices"))
    settings = get_shop_settings()
    return render_template("sales/invoice.html", sale=sale, items=items, payments=payments, settings=settings)


@sales_bp.route("/invoice/<int:sale_id>/pdf")
@login_required
def invoice_pdf(sale_id):
    sale, items, _ = SaleModel.get_by_id(sale_id)
    if not sale:
        flash("Invoice not found.", "danger")
        return redirect(url_for("farmer.invoices") if session.get("role") == "farmer" else url_for("sales.index"))
    if session.get("role") == "farmer" and sale["customer_id"] != session.get("customer_id"):
        flash("Access denied.", "danger")
        return redirect(url_for("farmer.invoices"))

    settings = get_shop_settings()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=15 * mm, leftMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>{settings['shop_name']}</b>", styles["Title"]))
    elements.append(Paragraph(f"{settings.get('tagline', '')}", styles["Normal"]))
    elements.append(Paragraph(f"{settings.get('address', '')} | Phone: {settings.get('phone', '')} | GSTIN: {settings.get('gst_number', 'N/A')}", styles["Normal"]))
    elements.append(Spacer(1, 8 * mm))

    meta_data = [
        ["Invoice No:", sale["invoice_number"], "Date:", str(sale["sale_date"])[:16]],
        ["Customer:", sale["customer_name"], "Mobile:", sale["customer_phone"]],
        ["Village:", sale.get("village") or "-", "Payment:", f"{sale['payment_method']} ({sale['payment_status']})"],
    ]
    meta_table = Table(meta_data, colWidths=[28 * mm, 62 * mm, 25 * mm, 65 * mm])
    meta_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 6 * mm))

    table_data = [["#", "Product", "Qty", "Price (Rs.)", "GST", "Amount (Rs.)"]]
    for idx, it in enumerate(items, 1):
        table_data.append([
            str(idx),
            f"{it['product_name']} ({it['unit']})",
            str(it["quantity"]),
            f"{float(it['selling_price']):.2f}",
            f"{float(it['gst_rate']):.1f}%",
            f"{float(it['subtotal']):.2f}",
        ])

    table_data.append(["", "", "", "", "Subtotal:", f"Rs. {float(sale['subtotal']):.2f}"])
    table_data.append(["", "", "", "", "Discount:", f"Rs. {float(sale['discount']):.2f}"])
    table_data.append(["", "", "", "", "Tax (GST):", f"Rs. {float(sale['tax_amount']):.2f}"])
    table_data.append(["", "", "", "", "Grand Total:", f"Rs. {float(sale['total_amount']):.2f}"])
    table_data.append(["", "", "", "", "Paid:", f"Rs. {float(sale['paid_amount']):.2f}"])
    pending = max(0.0, float(sale["total_amount"]) - float(sale["paid_amount"]))
    table_data.append(["", "", "", "", "Balance Due:", f"Rs. {pending:.2f}"])

    t = Table(table_data, colWidths=[10 * mm, 70 * mm, 18 * mm, 28 * mm, 24 * mm, 30 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#198754")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, len(items)), 0.5, colors.grey),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("FONTNAME", (-2, -3), (-1, -3), "Helvetica-Bold"),
        ("LINEABOVE", (-2, -6), (-1, -6), 0.75, colors.black),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 10 * mm))
    elements.append(Paragraph("Thank you for shopping with Shri Daneshwari Agro Kendra!", styles["Normal"]))

    doc.build(elements)
    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Invoice_{sale['invoice_number']}.pdf",
        mimetype="application/pdf",
    )


@sales_bp.route("/return/<int:sale_id>", methods=["POST"])
@staff_required
def return_item(sale_id):
    db = get_db()
    product_id = request.form.get("product_id", type=int)
    qty = request.form.get("quantity", type=int)
    reason = request.form.get("reason", "").strip() or "Customer sales return"

    if not product_id or not qty or qty <= 0:
        flash("Invalid return quantity.", "danger")
        return redirect(url_for("sales.invoice", sale_id=sale_id))

    sale_item = db.execute(
        "SELECT * FROM sale_items WHERE sale_id = ? AND product_id = ?",
        (sale_id, product_id),
    ).fetchone()
    if not sale_item or qty > sale_item["quantity"]:
        flash("Return quantity exceeds sold quantity.", "danger")
        return redirect(url_for("sales.invoice", sale_id=sale_id))

    try:
        refund_amt = float(sale_item["selling_price"]) * qty
        db.execute("UPDATE products SET quantity = quantity + ? WHERE product_id = ?", (qty, product_id))
        if sale_item.get("batch_id"):
            db.execute(
                "UPDATE product_batches SET quantity = quantity + ? WHERE batch_id = ?",
                (qty, sale_item["batch_id"]),
            )
        db.execute(
            """INSERT INTO returns (return_type, reference_id, product_id, quantity, amount, reason, created_by)
               VALUES ('SALE', ?, ?, ?, ?, ?, ?)""",
            (sale_id, product_id, qty, refund_amt, reason, session.get("user_id")),
        )
        db.execute(
            """INSERT INTO stock_movements (product_id, batch_id, movement_type, quantity, reference_id, remarks, created_by)
               VALUES (?, ?, 'SALE_RETURN', ?, ?, ?, ?)""",
            (product_id, sale_item.get("batch_id"), qty, sale_id, reason, session.get("user_id")),
        )
        db.commit()
        log_activity("SALE_RETURN", f"Returned {qty} units for sale #{sale_id}")
        flash("Sales return recorded and stock restored.", "success")
    except Exception as exc:
        db.rollback()
        flash(f"Failed to process sales return: {exc}", "danger")

    return redirect(url_for("sales.invoice", sale_id=sale_id))
