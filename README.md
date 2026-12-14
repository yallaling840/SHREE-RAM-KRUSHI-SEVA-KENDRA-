# SHREE RAM KRUSHI SEVA KENDRA Management System

A complete full-stack web application built with **Python Flask**, **Bootstrap 5**, and **MySQL / SQLite** to digitize and simplify the daily operations of an agricultural retail shop.

## Features (All 16 Modules)
1. **Admin & Staff Authentication**: Role-based login (`admin`, `staff`), Werkzeug password hashing, session management, change password.
2. **Dashboard Management**: Today's sales, monthly sales, pending Udhar, stock units, 7-day sales chart, low-stock & expiry alerts, recent transactions.
3. **Product Management**: Full CRUD, search & category filter, purchase/selling price, GST rate, unit, min stock, batch & expiry tracking, safe deactivation.
4. **Category Management**: Organize Fertilizers, Seeds, Pesticides, Herbicides, Organic Products, and Equipment.
5. **Inventory & Batch Tracking**: Opening + Purchases - Sales + Returns, batch-wise FEFO stock deduction, physical stock adjustment, movement history.
6. **Supplier Management**: Supplier CRUD, GSTIN, purchase history, pending payables.
7. **Purchase Management**: Multi-item supplier purchase entry, automatic stock & batch creation, duplicate invoice prevention, purchase returns.
8. **Customer / Farmer Management**: Farmer records with village, mobile, purchase history, and Udhar balance.
9. **Sales Management (POS)**: Multi-item billing cart, live non-expired stock validation, discount & GST calculation using `Decimal`, sales returns.
10. **Billing & Invoice Management**: Auto-incrementing `SDK-xxx` invoices, printable HTML view, **PDF invoice download**.
11. **Payment Management**: Cash, UPI, Bank Transfer, Card, Credit/Udhar, partial payments, printable payment receipts.
12. **Customer Credit / Udhar Ledger**: Outstanding balance tracking (`Credit Sales - Payments Received`).
13. **Expense Management**: Daily/monthly shop expenses (Rent, Electricity, Transport, Salary, etc.).
14. **Reports & Analytics**: Daily/Weekly/Monthly/Yearly sales, Product-wise sales, Stock valuation, Udhar report, Profit & Loss, **Excel & PDF export**.
15. **Low Stock & Expiry Alerts**: Topbar alert badge and dedicated Inventory Alerts view.
16. **Profile & Settings**: Shop details, invoice prefix, expiry alert threshold, and user account management.

## Quick Start (Zero-Config SQLite)
```powershell
.\.venv\Scripts\activate
python app.py
```
Open **http://127.0.0.1:5000** in your browser.
- **Admin Login**: `admin` / `admin123`
- **Staff Login**: `staff` / `staff123`

## Using MySQL 8.0
1. Import `database/schema.sql` into MySQL:
   ```sql
   SOURCE database/schema.sql;
   ```
2. Copy `.env.example` to `.env` and set `DB_TYPE=mysql` along with your `MYSQL_USER` and `MYSQL_PASSWORD`.
3. Run `python app.py`.

## Running Tests
```powershell
.\.venv\Scripts\pytest.exe -v
```
