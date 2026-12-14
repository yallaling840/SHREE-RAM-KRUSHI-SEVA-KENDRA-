import io
from datetime import date, timedelta
from flask import Blueprint, render_template, request, send_file
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from database.db import get_db
from utils import get_shop_settings, staff_required

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _get_report_data(start_date, end_date):
    db = get_db()

    sales_rows = db.execute(
        """SELECT s.invoice_number, DATE(s.sale_date) AS sdate, c.customer_name, c.village,
                  s.subtotal, s.discount, s.tax_amount, s.total_amount, s.paid_amount, s.payment_status
           FROM sales s
           JOIN customers c ON s.customer_id = c.customer_id
           WHERE DATE(s.sale_date) BETWEEN ? AND ?
           ORDER BY s.sale_date DESC""",
        (start_date, end_date),
    ).fetchall()

    product_sales = db.execute(
        """SELECT p.product_name, c.category_name, p.unit,
                  SUM(si.quantity) AS qty_sold,
                  SUM(si.subtotal) AS revenue,
                  SUM(si.quantity * si.purchase_price) AS cogs
           FROM sale_items si
           JOIN sales s ON si.sale_id = s.sale_id
           JOIN products p ON si.product_id = p.product_id
           JOIN categories c ON p.category_id = c.category_id
           WHERE DATE(s.sale_date) BETWEEN ? AND ?
           GROUP BY p.product_id, p.product_name, c.category_name, p.unit
           ORDER BY revenue DESC""",
        (start_date, end_date),
    ).fetchall()

    purchases_rows = db.execute(
        """SELECT p.invoice_number, p.purchase_date, sup.supplier_name, sup.company_name,
                  p.total_amount, p.paid_amount, p.payment_status
           FROM purchases p
           JOIN suppliers sup ON p.supplier_id = sup.supplier_id
           WHERE p.purchase_date BETWEEN ? AND ?
           ORDER BY p.purchase_date DESC""",
        (start_date, end_date),
    ).fetchall()

    stock_rows = db.execute(
        """SELECT p.product_name, c.category_name, p.quantity, p.unit, p.min_stock,
                  p.purchase_price, p.selling_price, (p.quantity * p.purchase_price) AS stock_value
           FROM products p
           JOIN categories c ON p.category_id = c.category_id
           WHERE p.is_active = 1
           ORDER BY p.product_name ASC"""
    ).fetchall()

    udhar_rows = db.execute(
        """SELECT c.customer_name, c.phone, c.village,
                  SUM(s.total_amount) AS total_billed,
                  SUM(s.paid_amount) AS total_paid,
                  SUM(s.total_amount - s.paid_amount) AS pending_balance
           FROM customers c
           JOIN sales s ON s.customer_id = c.customer_id
           GROUP BY c.customer_id, c.customer_name, c.phone, c.village
           HAVING pending_balance > 0
           ORDER BY pending_balance DESC"""
    ).fetchall()

    expense_rows = db.execute(
        """SELECT expense_name, category, amount, expense_date, description
           FROM expenses
           WHERE expense_date BETWEEN ? AND ?
           ORDER BY expense_date DESC""",
        (start_date, end_date),
    ).fetchall()

    payment_rows = db.execute(
        """SELECT p.payment_date, s.invoice_number, c.customer_name, p.amount, p.payment_method, p.reference_number
           FROM payments p
           JOIN sales s ON p.sale_id = s.sale_id
           JOIN customers c ON p.customer_id = c.customer_id
           WHERE DATE(p.payment_date) BETWEEN ? AND ?
           ORDER BY p.payment_date DESC""",
        (start_date, end_date),
    ).fetchall()

    net_sales = sum(float(r["total_amount"]) for r in sales_rows)
    total_cogs = sum(float(r["cogs"] or 0) for r in product_sales)
    gross_profit = net_sales - total_cogs
    total_expenses = sum(float(r["amount"]) for r in expense_rows)
    net_profit = gross_profit - total_expenses
    total_purchases = sum(float(r["total_amount"]) for r in purchases_rows)
    total_stock_value = sum(float(r["stock_value"] or 0) for r in stock_rows)
    total_udhar = sum(float(r["pending_balance"] or 0) for r in udhar_rows)

    return {
        "sales_rows": sales_rows,
        "product_sales": product_sales,
        "purchases_rows": purchases_rows,
        "stock_rows": stock_rows,
        "udhar_rows": udhar_rows,
        "expense_rows": expense_rows,
        "payment_rows": payment_rows,
        "summary": {
            "net_sales": net_sales,
            "total_cogs": total_cogs,
            "gross_profit": gross_profit,
            "total_expenses": total_expenses,
            "net_profit": net_profit,
            "total_purchases": total_purchases,
            "total_stock_value": total_stock_value,
            "total_udhar": total_udhar,
        },
    }


@reports_bp.route("/")
@staff_required
def index():
    today = date.today()
    period = request.args.get("period", "monthly")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")

    if not start_date or not end_date:
        end_date = today.isoformat()
        if period == "daily":
            start_date = today.isoformat()
        elif period == "weekly":
            start_date = (today - timedelta(days=7)).isoformat()
        elif period == "yearly":
            start_date = today.replace(month=1, day=1).isoformat()
        else:
            start_date = today.replace(day=1).isoformat()

    data = _get_report_data(start_date, end_date)
    return render_template(
        "reports/index.html",
        period=period,
        start_date=start_date,
        end_date=end_date,
        **data,
    )


@reports_bp.route("/export/excel")
@staff_required
def export_excel():
    today = date.today()
    start_date = request.args.get("start_date") or today.replace(day=1).isoformat()
    end_date = request.args.get("end_date") or today.isoformat()
    data = _get_report_data(start_date, end_date)

    wb = Workbook()
    ws_sum = wb.active
    ws_sum.title = "Profit & Loss"
    ws_sum.append(["SHREE RAM KRUSHI SEVA KENDRA - Business Report", f"{start_date} to {end_date}"])
    ws_sum.append([])
    for k, v in data["summary"].items():
        ws_sum.append([k.replace("_", " ").title(), round(v, 2)])

    ws_sales = wb.create_sheet("Sales")
    ws_sales.append(["Invoice", "Date", "Customer", "Village", "Subtotal", "Discount", "Tax", "Total", "Paid", "Status"])
    for r in data["sales_rows"]:
        ws_sales.append([r["invoice_number"], str(r["sdate"]), r["customer_name"], r["village"], float(r["subtotal"]), float(r["discount"]), float(r["tax_amount"]), float(r["total_amount"]), float(r["paid_amount"]), r["payment_status"]])

    ws_stock = wb.create_sheet("Stock")
    ws_stock.append(["Product", "Category", "Qty", "Unit", "Min Stock", "Purchase Price", "Selling Price", "Stock Value"])
    for r in data["stock_rows"]:
        ws_stock.append([r["product_name"], r["category_name"], r["quantity"], r["unit"], r["min_stock"], float(r["purchase_price"]), float(r["selling_price"]), float(r["stock_value"])])

    ws_udhar = wb.create_sheet("Pending Udhar")
    ws_udhar.append(["Customer", "Phone", "Village", "Total Billed", "Total Paid", "Pending Balance"])
    for r in data["udhar_rows"]:
        ws_udhar.append([r["customer_name"], r["phone"], r["village"], float(r["total_billed"]), float(r["total_paid"]), float(r["pending_balance"])])

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(
        out,
        as_attachment=True,
        download_name=f"Agro_Report_{start_date}_to_{end_date}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@reports_bp.route("/export/pdf")
@staff_required
def export_pdf():
    today = date.today()
    start_date = request.args.get("start_date") or today.replace(day=1).isoformat()
    end_date = request.args.get("end_date") or today.isoformat()
    data = _get_report_data(start_date, end_date)
    settings = get_shop_settings()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), rightMargin=12 * mm, leftMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{settings['shop_name']} - Business & Analytics Report</b>", styles["Title"]),
        Paragraph(f"Period: {start_date} to {end_date}", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]

    s = data["summary"]
    sum_table = Table([
        ["Net Sales", "COGS", "Gross Profit", "Expenses", "Net Profit", "Purchases", "Pending Udhar"],
        [
            f"Rs. {s['net_sales']:.2f}",
            f"Rs. {s['total_cogs']:.2f}",
            f"Rs. {s['gross_profit']:.2f}",
            f"Rs. {s['total_expenses']:.2f}",
            f"Rs. {s['net_profit']:.2f}",
            f"Rs. {s['total_purchases']:.2f}",
            f"Rs. {s['total_udhar']:.2f}",
        ],
    ])
    sum_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#198754")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    elements.append(sum_table)
    elements.append(Spacer(1, 8 * mm))

    elements.append(Paragraph("<b>Sales Transactions</b>", styles["Heading3"]))
    sales_data = [["Invoice", "Date", "Customer", "Total (Rs.)", "Paid (Rs.)", "Status"]]
    for r in data["sales_rows"][:30]:
        sales_data.append([
            r["invoice_number"],
            str(r["sdate"]),
            r["customer_name"],
            f"{float(r['total_amount']):.2f}",
            f"{float(r['paid_amount']):.2f}",
            r["payment_status"],
        ])
    t = Table(sales_data, colWidths=[35 * mm, 35 * mm, 75 * mm, 35 * mm, 35 * mm, 35 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#145a32")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
    ]))
    elements.append(t)

    doc.build(elements)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"Agro_Report_{start_date}_to_{end_date}.pdf",
        mimetype="application/pdf",
    )
