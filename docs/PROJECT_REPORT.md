# SHREE RAM KRUSHI SEVA KENDRA Management System — Complete Project Report

## Chapter 1: Introduction
The **SHREE RAM KRUSHI SEVA KENDRA Management System** is a full-stack web application designed to digitize and simplify the daily business operations of an agricultural retail shop. It replaces manual registers and paper billing with a centralized web platform for managing fertilizers, seeds, pesticides, herbicides, agricultural equipment, batch-wise inventory, supplier purchases, farmer billing, Udhar (credit) ledgers, shop expenses, and financial reports.

## Chapter 2: Existing System
Traditional agricultural shops maintain daily records in physical notebooks and paper bill books. This leads to:
- Calculation errors in billing, GST, and discounts.
- Difficulty tracking real-time stock, batch numbers, and pesticide/seed expiry dates.
- Forgotten farmer credit (Udhar) balances and supplier dues.
- Time-consuming manual preparation of daily, monthly, and yearly profit/loss reports.

## Chapter 3: Proposed System
The proposed system uses a **Three-Tier Architecture**:
- **Presentation Layer**: HTML5, CSS3, JavaScript, Bootstrap 5, Chart.js.
- **Application Layer**: Python 3 + Flask + Werkzeug + ReportLab (PDF) + OpenPyXL (Excel).
- **Database Layer**: MySQL 8.0+ (with zero-config SQLite support for local development).

## Chapter 4: Requirement Analysis
### Functional Requirements
1. Secure Admin and Staff authentication with hashed passwords and role-based access.
2. Product & Category CRUD with search, filtering, GST rate, and minimum stock thresholds.
3. Batch-wise inventory tracking with FEFO deduction, expiry alerts, and physical stock adjustments.
4. Supplier & Purchase management with automatic stock updates and purchase returns.
5. Farmer/Customer management with village tracking and Udhar (credit) ledgers.
6. Multi-item Sales/POS billing with non-expired stock checks, GST calculation, printable invoices, and PDF download.
7. Partial/Full Payment tracking with printable receipts.
8. Expense tracking and comprehensive Reports (Daily/Weekly/Monthly/Yearly, Profit & Loss, Stock Valuation, Excel & PDF exports).

### Non-Functional Requirements
Security, Performance, Usability, Reliability, Data Integrity (ACID transactions & `Decimal` arithmetic), Responsiveness, and Maintainability.

## Chapter 5: System Design

### ER Diagram
```mermaid
erDiagram
    USERS ||--o{ SALES : creates
    USERS ||--o{ PURCHASES : records
    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--o{ PRODUCT_BATCHES : has
    PRODUCTS ||--o{ STOCK_MOVEMENTS : tracks
    SUPPLIERS ||--o{ PURCHASES : supplies
    PURCHASES ||--|{ PURCHASE_ITEMS : contains
    PRODUCTS ||--o{ PURCHASE_ITEMS : purchased_in
    CUSTOMERS ||--o{ SALES : makes
    SALES ||--|{ SALE_ITEMS : contains
    PRODUCTS ||--o{ SALE_ITEMS : sold_in
    SALES ||--o{ PAYMENTS : receives
    CUSTOMERS ||--o{ PAYMENTS : pays
```

### Level 0 DFD (Context Diagram)
```mermaid
flowchart LR
    A[Admin / Shop Owner] -->|Manage Products, Purchases, Reports| S((SHREE RAM KRUSHI SEVA KENDRA System))
    B[Staff] -->|Billing, Payments, Customers| S
    C[Customer / Farmer] -->|Orders & Payments| B
    S -->|Invoices, Receipts, Alerts| A
    S -->|Invoices & Receipts| C
    S <-->|Read / Write Records| D[(MySQL / SQLite Database)]
```

### Activity Diagram — Sales & Billing Process
```mermaid
flowchart TD
    Start([Start]) --> Login[Login to System]
    Login --> OpenPOS[Open New Sale / POS]
    OpenPOS --> SelectCust[Select Farmer / Customer]
    SelectCust --> AddProd[Select Product & Quantity]
    AddProd --> CheckStock{Non-Expired Stock Available?}
    CheckStock -- No --> Error[Show Stock Error] --> AddProd
    CheckStock -- Yes --> Calc[Calculate Subtotal, Discount & GST]
    Calc --> PayMethod[Select Payment Method & Paid Amount]
    PayMethod --> SaveTx[Save Sale, Deduct Stock & Log Movement in DB Transaction]
    SaveTx --> Invoice[Generate Printable / PDF Invoice]
    Invoice --> End([End])
```

### Sequence Diagram — Purchase Process
```mermaid
sequenceDiagram
    actor Admin
    participant UI as Frontend (Bootstrap 5)
    participant Flask as Backend (Flask)
    participant DB as Database (MySQL/SQLite)
    Admin->>UI: Enter Supplier, Invoice No & Items
    UI->>Flask: POST /purchases/add
    Flask->>DB: Validate Duplicate Invoice & Supplier
    Flask->>DB: Insert Purchase, Purchase Items, Batches & Update Stock
    DB-->>Flask: Commit Transaction
    Flask-->>UI: Redirect to Purchase View
    UI-->>Admin: Display Updated Stock & Invoice
```

## Chapter 6: Database Design
Core tables implemented in `database/schema.sql` and `database/db.py`:
1. `users`
2. `categories`
3. `products`
4. `product_batches`
5. `suppliers`
6. `customers`
7. `purchases`
8. `purchase_items`
9. `sales`
10. `sale_items`
11. `payments`
12. `expenses`
13. `stock_movements`
14. `returns`
15. `shop_settings`
16. `activity_logs`

## Chapter 7: Implementation
Implemented modularly using Flask Blueprints (`routes/`), Model classes (`models/`), shared `Decimal` & security utilities (`utils.py`), and Jinja2 templates (`templates/`).

## Chapter 8: Testing
Automated `pytest` suite (`tests/test_app.py`) verifies:
- Login success, invalid credentials rejection, and logout.
- Product creation and required-field validation.
- Purchase recording increasing product stock.
- Sales recording decreasing stock, rejecting insufficient stock, and blocking expired batches.
- Partial payment recording updating invoice status and pending balance.
- Reports rendering and PDF/Excel export endpoints returning HTTP 200.

## Chapter 9 & 10: Results and Conclusion
The system successfully digitizes agricultural shop operations into a single responsive web application, reducing manual calculation errors, preventing expired stock sales, and providing instant Udhar tracking and Profit & Loss analytics.

## Chapter 11: Future Enhancements
1. Android Mobile App
2. Barcode / QR Code Scanning
3. Weather Forecast Integration for Farmers
4. WhatsApp Invoice & Udhar Reminders
5. AI-Based Seasonal Demand Forecasting
6. Online Farmer Ordering Portal & Cloud Backup

## Project Viva Questions & Answers
1. **Purpose**: Digitize agricultural shop billing, inventory, purchases, Udhar, and reporting.
2. **Tech Stack**: Python, Flask, MySQL/SQLite, HTML5, CSS3, JavaScript, Bootstrap 5.
3. **Stock Formula**: `Available Stock = Opening Stock + Purchases - Sales + Returns` (with non-expired batch validation).
4. **Security**: Werkzeug password hashing (`generate_password_hash`), parameterized SQL queries, role-based access decorators.
5. **Money Calculations**: Handled with Python's `decimal.Decimal` (`ROUND_HALF_UP`) to avoid floating-point rounding errors.
