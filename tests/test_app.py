import json
import os
import tempfile
from datetime import date, timedelta
import pytest
from app import create_app
from database.db import get_db


@pytest.fixture
def client():
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(db_fd)
    app = create_app({
        "TESTING": True,
        "DB_TYPE": "sqlite",
        "SQLITE_DB_PATH": db_path,
        "SECRET_KEY": "test-secret",
    })
    with app.test_client() as client:
        yield client, app
    if os.path.exists(db_path):
        os.remove(db_path)


def login_admin(client):
    return client.post("/login", data={"username": "admin", "password": "admin123"}, follow_redirects=True)


def test_login_success_and_failure(client):
    c, _ = client
    resp = c.post("/login", data={"username": "admin", "password": "wrong"}, follow_redirects=True)
    assert b"Invalid username or password" in resp.data

    resp = login_admin(c)
    assert b"Business Dashboard" in resp.data

    resp = c.get("/logout", follow_redirects=True)
    assert b"Sign In" in resp.data


def test_product_crud_and_validation(client):
    c, _ = client
    login_admin(c)

    # Missing required fields
    resp = c.post("/products/add", data={"product_name": ""}, follow_redirects=True)
    assert b"Product name and category are required" in resp.data

    # Add valid product
    resp = c.post("/products/add", data={
        "product_name": "Potash MOP",
        "category_id": 1,
        "company_name": "IPL",
        "purchase_price": "900.00",
        "selling_price": "1050.00",
        "gst_rate": "5.00",
        "quantity": "20",
        "unit": "Bags",
        "min_stock": "5",
    }, follow_redirects=True)
    assert b"Potash MOP" in resp.data


def test_purchase_increases_stock(client):
    c, app = client
    login_admin(c)

    with app.app_context():
        before = get_db().execute("SELECT quantity FROM products WHERE product_id = 1").fetchone()["quantity"]

    items = [{"product_id": 1, "quantity": 10, "purchase_price": "250.00", "batch_number": "TEST-B1"}]
    resp = c.post("/purchases/add", data={
        "supplier_id": 1,
        "invoice_number": "SUP-TEST-01",
        "purchase_date": date.today().isoformat(),
        "items_json": json.dumps(items),
    }, follow_redirects=True)
    assert b"Purchase recorded and stock updated successfully" in resp.data

    with app.app_context():
        after = get_db().execute("SELECT quantity FROM products WHERE product_id = 1").fetchone()["quantity"]
    assert after == before + 10


def test_sale_decreases_stock_and_rejects_excess_and_expired(client):
    c, app = client
    login_admin(c)

    with app.app_context():
        before = get_db().execute("SELECT quantity FROM products WHERE product_id = 1").fetchone()["quantity"]

    # Valid sale of 2 bags
    items = [{"product_id": 1, "quantity": 2, "selling_price": "300.00"}]
    resp = c.post("/sales/new", data={
        "customer_id": 1,
        "invoice_number": "SDK-TEST-01",
        "discount": "0.00",
        "payment_method": "Cash",
        "paid_amount": "630.00",
        "items_json": json.dumps(items),
    }, follow_redirects=True)
    assert b"SDK-TEST-01" in resp.data

    with app.app_context():
        after = get_db().execute("SELECT quantity FROM products WHERE product_id = 1").fetchone()["quantity"]
    assert after == before - 2

    # Excess stock rejected
    excess_items = [{"product_id": 1, "quantity": 9999, "selling_price": "300.00"}]
    resp = c.post("/sales/new", data={
        "customer_id": 1,
        "invoice_number": "SDK-TEST-02",
        "items_json": json.dumps(excess_items),
    }, follow_redirects=True)
    assert b"Insufficient non-expired stock" in resp.data

    # Expired batch cannot be sold
    with app.app_context():
        db = get_db()
        db.execute("UPDATE product_batches SET expiry_date = ? WHERE product_id = 6", ((date.today() - timedelta(days=5)).isoformat(),))
        db.commit()

    exp_items = [{"product_id": 6, "quantity": 1, "selling_price": "450.00"}]
    resp = c.post("/sales/new", data={
        "customer_id": 1,
        "invoice_number": "SDK-TEST-03",
        "items_json": json.dumps(exp_items),
    }, follow_redirects=True)
    assert b"Insufficient non-expired stock" in resp.data


def test_partial_payment_and_reports_and_pdf(client):
    c, app = client
    login_admin(c)

    # Partial payment on seeded SDK-001 (total 3150, paid 2000, due 1150)
    resp = c.post("/payments/record", data={
        "sale_id": 1,
        "amount": "500.00",
        "payment_method": "UPI",
    }, follow_redirects=True)
    assert b"Payment of" in resp.data

    with app.app_context():
        sale = get_db().execute("SELECT paid_amount, payment_status FROM sales WHERE sale_id = 1").fetchone()
    assert float(sale["paid_amount"]) == 2500.0
    assert sale["payment_status"] == "Partial"

    # Reports & PDF/Excel exports
    assert c.get("/reports/").status_code == 200
    assert c.get("/reports/export/excel").status_code == 200
    assert c.get("/reports/export/pdf").status_code == 200
    assert c.get("/sales/invoice/1/pdf").status_code == 200


def test_farmer_portal_registration_and_role_separation(client):
    c, _ = client

    # Demo farmer login
    resp = c.post("/login", data={"username": "farmer", "password": "farmer123"}, follow_redirects=True)
    assert b"Basavaraj Gowda" in resp.data
    assert b"My Recent Invoices" in resp.data

    # Farmer can browse products, invoices, profile, and download own invoice PDF
    assert c.get("/farmer/products").status_code == 200
    assert c.get("/farmer/invoices").status_code == 200
    assert c.get("/farmer/profile").status_code == 200
    assert c.get("/sales/invoice/1/pdf").status_code == 200

    # Farmer is blocked from admin/staff routes and redirected to Farmer Portal
    resp = c.get("/products/", follow_redirects=True)
    assert b"shop staff and administrators only" in resp.data
    resp = c.get("/reports/", follow_redirects=True)
    assert b"shop staff and administrators only" in resp.data

    c.get("/logout")

    # New farmer self-registration
    resp = c.post("/register", data={
        "full_name": "Raju Patil",
        "phone": "9876501234",
        "village": "Dharwad",
        "address": "Main Road",
        "username": "raju_farmer",
        "password": "password123",
        "confirm_password": "password123",
    }, follow_redirects=True)
    assert b"Farmer account registered" in resp.data

    resp = c.post("/login", data={"username": "raju_farmer", "password": "password123"}, follow_redirects=True)
    assert b"Raju Patil" in resp.data


def test_farmer_contact_and_complaint_workflow(client):
    c, _ = client

    # Farmer logs in and raises a complaint
    c.post("/login", data={"username": "farmer", "password": "farmer123"}, follow_redirects=True)
    resp = c.post("/farmer/contact", data={
        "category": "Product Quality",
        "subject": "Urea bag torn",
        "message": "One bag of Urea delivered had a small tear.",
    }, follow_redirects=True)
    assert b"sent to the shop owner" in resp.data
    assert b"Urea bag torn" in resp.data
    c.get("/logout")

    # Admin logs in, views complaint, and replies/resolves
    login_admin(c)
    resp = c.get("/complaints/")
    assert b"Urea bag torn" in resp.data

    resp = c.post("/complaints/reply/1", data={
        "status": "Resolved",
        "admin_reply": "We will replace the torn bag tomorrow.",
    }, follow_redirects=True)
    assert b"Resolved" in resp.data
    c.get("/logout")

    # Farmer logs back in and sees the reply
    c.post("/login", data={"username": "farmer", "password": "farmer123"}, follow_redirects=True)
    resp = c.get("/farmer/contact")
    assert b"We will replace the torn bag tomorrow." in resp.data


def test_farmer_cart_and_checkout(client):
    c, app = client

    c.post("/login", data={"username": "farmer", "password": "farmer123"}, follow_redirects=True)

    with app.app_context():
        before = get_db().execute("SELECT quantity FROM products WHERE product_id = 1").fetchone()["quantity"]

    # Add 3 bags of Urea to cart
    resp = c.post("/farmer/cart/add", data={"product_id": 1, "quantity": 3}, follow_redirects=True)
    assert b"Added 3" in resp.data

    # Update quantity to 4
    resp = c.post("/farmer/cart/update", data={"product_id": 1, "quantity": 4}, follow_redirects=True)
    assert b"Urea (Neem Coated)" in resp.data

    # Checkout
    resp = c.post("/farmer/checkout", data={
        "payment_method": "UPI",
        "notes": "Pickup at 5 PM",
    }, follow_redirects=True)
    assert b"Order placed successfully" in resp.data
    assert b"AGRICULTURAL PRODUCTS SALES INVOICE" in resp.data

    with app.app_context():
        after = get_db().execute("SELECT quantity FROM products WHERE product_id = 1").fetchone()["quantity"]
    assert after == before - 4



