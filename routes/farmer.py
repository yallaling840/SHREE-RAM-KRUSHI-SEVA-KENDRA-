from decimal import Decimal, ROUND_HALF_UP
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from database.db import get_db
from models.customer import CustomerModel
from models.product import ProductModel
from models.sale import SaleModel
from models.user import UserModel
from utils import farmer_required, get_next_invoice_number, get_shop_settings, log_activity, to_decimal

farmer_bp = Blueprint("farmer", __name__, url_prefix="/farmer")


@farmer_bp.route("/")
@farmer_required
def dashboard():
    db = get_db()
    customer_id = session.get("customer_id")
    customer = CustomerModel.get_by_id(customer_id) if customer_id else None

    recent_sales = []
    recent_payments = []
    if customer_id:
        recent_sales = db.execute(
            "SELECT * FROM sales WHERE customer_id = ? ORDER BY sale_date DESC LIMIT 5",
            (customer_id,),
        ).fetchall()
        recent_payments = db.execute(
            """SELECT p.*, s.invoice_number
               FROM payments p
               JOIN sales s ON p.sale_id = s.sale_id
               WHERE p.customer_id = ?
               ORDER BY p.payment_date DESC LIMIT 5""",
            (customer_id,),
        ).fetchall()

    return render_template(
        "farmer/dashboard.html",
        customer=customer,
        recent_sales=recent_sales,
        recent_payments=recent_payments,
    )


@farmer_bp.route("/products")
@farmer_required
def products():
    db = get_db()
    search = request.args.get("search", "").strip()
    category_id = request.args.get("category_id", type=int)
    products_list = ProductModel.get_all(search=search, category_id=category_id)
    categories = db.execute("SELECT * FROM categories WHERE is_active = 1 ORDER BY category_name ASC").fetchall()

    grouped_products = {}
    for p in products_list:
        grouped_products.setdefault(p["category_name"], []).append(p)

    return render_template(
        "farmer/products.html",
        products=products_list,
        grouped_products=grouped_products,
        categories=categories,
        search=search,
        selected_category=category_id,
    )


@farmer_bp.route("/invoices")
@farmer_required
def invoices():
    db = get_db()
    customer_id = session.get("customer_id")
    sales = []
    payments = []
    if customer_id:
        sales = db.execute(
            "SELECT * FROM sales WHERE customer_id = ? ORDER BY sale_date DESC",
            (customer_id,),
        ).fetchall()
        payments = db.execute(
            """SELECT p.*, s.invoice_number
               FROM payments p
               JOIN sales s ON p.sale_id = s.sale_id
               WHERE p.customer_id = ?
               ORDER BY p.payment_date DESC""",
            (customer_id,),
        ).fetchall()
    return render_template("farmer/invoices.html", sales=sales, payments=payments)


@farmer_bp.route("/profile", methods=["GET", "POST"])
@farmer_required
def profile():
    db = get_db()
    customer_id = session.get("customer_id")
    customer = CustomerModel.get_by_id(customer_id) if customer_id else None

    if request.method == "POST":
        action = request.form.get("action")
        if action == "update_profile" and customer_id:
            full_name = request.form.get("customer_name", "").strip()
            phone = request.form.get("phone", "").strip()
            village = request.form.get("village", "").strip()
            address = request.form.get("address", "").strip()
            if full_name and phone:
                db.execute(
                    "UPDATE customers SET customer_name = ?, phone = ?, village = ?, address = ? WHERE customer_id = ?",
                    (full_name, phone, village, address, customer_id),
                )
                db.execute(
                    "UPDATE users SET full_name = ?, phone = ? WHERE user_id = ?",
                    (full_name, phone, session["user_id"]),
                )
                db.commit()
                session["full_name"] = full_name
                log_activity("FARMER_PROFILE_UPDATE", "Farmer updated profile")
                flash("Profile updated successfully.", "success")
            else:
                flash("Name and mobile number are required.", "danger")
        elif action == "change_password":
            curr = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            conf = request.form.get("confirm_password", "")
            user = UserModel.get_by_id(session["user_id"])
            if not UserModel.verify_password(user, curr):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 6 or new_pw != conf:
                flash("New passwords must match and be at least 6 characters.", "warning")
            else:
                UserModel.update_password(session["user_id"], new_pw)
                flash("Password changed successfully.", "success")

        return redirect(url_for("farmer.profile"))

    return render_template("farmer/profile.html", customer=customer)


@farmer_bp.route("/contact", methods=["GET", "POST"])
@farmer_required
def contact():
    db = get_db()
    customer_id = session.get("customer_id")
    settings = get_shop_settings()

    if request.method == "POST":
        category = request.form.get("category", "General Inquiry").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        if not subject or not message:
            flash("Subject and message are required.", "danger")
            return redirect(url_for("farmer.contact"))

        if not customer_id:
            flash("Customer profile not linked to your account.", "danger")
            return redirect(url_for("farmer.contact"))

        db.execute(
            """INSERT INTO complaints (customer_id, user_id, category, subject, message, status)
               VALUES (?, ?, ?, ?, ?, 'Open')""",
            (customer_id, session.get("user_id"), category, subject, message),
        )
        db.commit()
        log_activity("RAISE_COMPLAINT", f"Farmer raised complaint: {subject}")
        flash("Your complaint / inquiry has been sent to the shop owner!", "success")
        return redirect(url_for("farmer.contact"))

    complaints = []
    if customer_id:
        complaints = db.execute(
            "SELECT * FROM complaints WHERE customer_id = ? ORDER BY created_at DESC, complaint_id DESC",
            (customer_id,),
        ).fetchall()

    return render_template("farmer/contact.html", settings=settings, complaints=complaints)


@farmer_bp.route("/cart")
@farmer_required
def cart():
    raw_cart = session.get("farmer_cart", {})
    cart_items = []
    subtotal = Decimal("0.00")
    total_tax = Decimal("0.00")

    for pid_str, qty in list(raw_cart.items()):
        pid = int(pid_str)
        product = ProductModel.get_by_id(pid)
        if not product or not product["is_active"]:
            continue
        saleable = ProductModel.get_saleable_stock(pid)
        qty = min(int(qty), saleable) if saleable > 0 else 0
        if qty <= 0:
            continue
        price = to_decimal(product["selling_price"])
        gst_rate = to_decimal(product["gst_rate"])
        line_sub = (price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        line_tax = (line_sub * gst_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        subtotal += line_sub
        total_tax += line_tax
        cart_items.append({
            "product": product,
            "quantity": qty,
            "saleable": saleable,
            "line_sub": line_sub,
            "line_tax": line_tax,
        })

    grand_total = (subtotal + total_tax).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return render_template(
        "farmer/cart.html",
        cart_items=cart_items,
        subtotal=subtotal,
        total_tax=total_tax,
        grand_total=grand_total,
    )


@farmer_bp.route("/cart/add", methods=["POST"])
@farmer_required
def cart_add():
    product_id = request.form.get("product_id", type=int)
    qty = request.form.get("quantity", type=int, default=1)
    if not product_id or qty <= 0:
        flash("Please enter a valid quantity.", "danger")
        return redirect(url_for("farmer.products"))

    product = ProductModel.get_by_id(product_id)
    if not product or not product["is_active"]:
        flash("Product not found.", "danger")
        return redirect(url_for("farmer.products"))

    saleable = ProductModel.get_saleable_stock(product_id)
    cart_data = session.get("farmer_cart", {})
    current_qty = int(cart_data.get(str(product_id), 0))
    new_qty = current_qty + qty

    if new_qty > saleable:
        flash(f"Only {saleable} {product['unit']} available in stock for {product['product_name']}.", "warning")
        return redirect(url_for("farmer.products"))

    cart_data[str(product_id)] = new_qty
    session["farmer_cart"] = cart_data
    session.modified = True
    flash(f"Added {qty} {product['unit']} of {product['product_name']} to your cart.", "success")
    return redirect(url_for("farmer.products"))


@farmer_bp.route("/cart/update", methods=["POST"])
@farmer_required
def cart_update():
    product_id = request.form.get("product_id", type=int)
    qty = request.form.get("quantity", type=int, default=1)
    cart_data = session.get("farmer_cart", {})

    if not product_id or str(product_id) not in cart_data:
        return redirect(url_for("farmer.cart"))

    if qty <= 0:
        cart_data.pop(str(product_id), None)
    else:
        saleable = ProductModel.get_saleable_stock(product_id)
        if qty > saleable:
            flash(f"Maximum available stock is {saleable}.", "warning")
            qty = saleable
        if qty > 0:
            cart_data[str(product_id)] = qty
        else:
            cart_data.pop(str(product_id), None)

    session["farmer_cart"] = cart_data
    session.modified = True
    return redirect(url_for("farmer.cart"))


@farmer_bp.route("/cart/remove/<int:product_id>", methods=["POST"])
@farmer_required
def cart_remove(product_id):
    cart_data = session.get("farmer_cart", {})
    cart_data.pop(str(product_id), None)
    session["farmer_cart"] = cart_data
    session.modified = True
    flash("Item removed from cart.", "info")
    return redirect(url_for("farmer.cart"))


@farmer_bp.route("/checkout", methods=["POST"])
@farmer_required
def checkout():
    customer_id = session.get("customer_id")
    if not customer_id:
        flash("Your account is not linked to a customer profile.", "danger")
        return redirect(url_for("farmer.cart"))

    cart_data = session.get("farmer_cart", {})
    if not cart_data:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("farmer.products"))

    payment_method = request.form.get("payment_method", "Cash on Delivery")
    notes = request.form.get("notes", "").strip() or "Online order from Farmer Portal"

    items = [{"product_id": int(pid), "quantity": int(qty)} for pid, qty in cart_data.items() if int(qty) > 0]
    invoice_number = get_next_invoice_number()

    try:
        paid_amount = "0.00" if payment_method in ("Credit / Udhar", "Cash on Delivery") else None
        sale_id = SaleModel.create_sale(
            customer_id=customer_id,
            invoice_number=invoice_number,
            items=items,
            discount="0.00",
            payment_method=payment_method,
            paid_amount=paid_amount,
            notes=notes,
            user_id=session.get("user_id"),
        )
        session["farmer_cart"] = {}
        session.modified = True
        log_activity("FARMER_ORDER", f"Farmer placed order {invoice_number}")
        flash(f"Order placed successfully! Invoice {invoice_number} generated.", "success")
        return redirect(url_for("sales.invoice", sale_id=sale_id))
    except Exception as exc:
        flash(f"Checkout failed: {exc}", "danger")
        return redirect(url_for("farmer.cart"))
