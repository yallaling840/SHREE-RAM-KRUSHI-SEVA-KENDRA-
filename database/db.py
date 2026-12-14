import os
import sqlite3
from datetime import date, datetime, timedelta
from flask import current_app, g
from werkzeug.security import generate_password_hash

try:
    import pymysql
    import pymysql.cursors
except ImportError:
    pymysql = None


class UnifiedCursor:
    """Wraps SQLite or PyMySQL cursor so queries use '?' placeholders and return dicts."""

    def __init__(self, cursor, db_type):
        self._cursor = cursor
        self._db_type = db_type

    def _adapt_sql(self, sql):
        if self._db_type == "mysql":
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql, params=None):
        adapted = self._adapt_sql(sql)
        if params is None:
            return self._cursor.execute(adapted)
        return self._cursor.execute(adapted, params)

    def executemany(self, sql, seq_of_params):
        adapted = self._adapt_sql(sql)
        return self._cursor.executemany(adapted, seq_of_params)

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        if isinstance(row, sqlite3.Row):
            return dict(row)
        return row

    def fetchall(self):
        rows = self._cursor.fetchall()
        if not rows:
            return []
        if isinstance(rows[0], sqlite3.Row):
            return [dict(r) for r in rows]
        return list(rows)

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount


class UnifiedConnection:
    """Wraps SQLite or PyMySQL connection with consistent commit/rollback/cursor API."""

    def __init__(self, conn, db_type):
        self._conn = conn
        self._db_type = db_type

    def cursor(self):
        if self._db_type == "mysql":
            return UnifiedCursor(self._conn.cursor(pymysql.cursors.DictCursor), "mysql")
        return UnifiedCursor(self._conn.cursor(), "sqlite")

    def execute(self, sql, params=None):
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def create_connection(config=None):
    if config is None:
        config = current_app.config
    db_type = config.get("DB_TYPE", "sqlite").lower()

    if db_type == "mysql":
        if pymysql is None:
            raise RuntimeError("PyMySQL is required for MySQL connections.")
        conn = pymysql.connect(
            host=config["MYSQL_HOST"],
            port=config["MYSQL_PORT"],
            user=config["MYSQL_USER"],
            password=config["MYSQL_PASSWORD"],
            database=config["MYSQL_DB"],
            charset="utf8mb4",
            autocommit=False,
        )
        return UnifiedConnection(conn, "mysql")

    db_path = config["SQLITE_DB_PATH"]
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return UnifiedConnection(conn, "sqlite")


def get_db():
    if "db" not in g:
        g.db = create_connection()
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(100) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    password VARCHAR(255) NOT NULL,
    role VARCHAR(30) NOT NULL DEFAULT 'staff',
    customer_id INTEGER NULL,
    email VARCHAR(100),
    phone VARCHAR(15),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL,
    product_name VARCHAR(150) NOT NULL,
    company_name VARCHAR(100),
    description TEXT,
    purchase_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    selling_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    gst_rate DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
    quantity INTEGER NOT NULL DEFAULT 0,
    unit VARCHAR(30) NOT NULL DEFAULT 'Bags',
    min_stock INTEGER NOT NULL DEFAULT 10,
    image_path VARCHAR(255),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (category_id) REFERENCES categories(category_id)
);

CREATE TABLE IF NOT EXISTS product_batches (
    batch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    batch_number VARCHAR(80) NOT NULL,
    mfg_date DATE,
    expiry_date DATE,
    quantity INTEGER NOT NULL DEFAULT 0,
    purchase_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_name VARCHAR(150) NOT NULL,
    company_name VARCHAR(150),
    phone VARCHAR(15) NOT NULL,
    email VARCHAR(100),
    address TEXT,
    gst_number VARCHAR(20),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name VARCHAR(150) NOT NULL,
    phone VARCHAR(15) NOT NULL,
    village VARCHAR(100),
    address TEXT,
    email VARCHAR(100),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchases (
    purchase_id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL,
    invoice_number VARCHAR(50) NOT NULL UNIQUE,
    purchase_date DATE NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    paid_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    payment_status VARCHAR(30) NOT NULL DEFAULT 'Paid',
    notes TEXT,
    created_by INTEGER,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
    FOREIGN KEY (created_by) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS purchase_items (
    purchase_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    purchase_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    batch_number VARCHAR(80),
    mfg_date DATE,
    expiry_date DATE,
    quantity INTEGER NOT NULL,
    purchase_price DECIMAL(10, 2) NOT NULL,
    subtotal DECIMAL(10, 2) NOT NULL,
    FOREIGN KEY (purchase_id) REFERENCES purchases(purchase_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS sales (
    sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    invoice_number VARCHAR(50) NOT NULL UNIQUE,
    sale_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    subtotal DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    discount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    tax_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    total_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    paid_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    payment_method VARCHAR(30) NOT NULL DEFAULT 'Cash',
    payment_status VARCHAR(30) NOT NULL DEFAULT 'Paid',
    notes TEXT,
    created_by INTEGER,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (created_by) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS sale_items (
    sale_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    batch_id INTEGER,
    quantity INTEGER NOT NULL,
    purchase_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    selling_price DECIMAL(10, 2) NOT NULL,
    gst_rate DECIMAL(5, 2) NOT NULL DEFAULT 0.00,
    tax_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    subtotal DECIMAL(10, 2) NOT NULL,
    FOREIGN KEY (sale_id) REFERENCES sales(sale_id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL,
    customer_id INTEGER NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    payment_method VARCHAR(30) NOT NULL DEFAULT 'Cash',
    payment_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reference_number VARCHAR(100),
    notes TEXT,
    recorded_by INTEGER,
    FOREIGN KEY (sale_id) REFERENCES sales(sale_id),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE IF NOT EXISTS expenses (
    expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
    expense_name VARCHAR(150) NOT NULL,
    category VARCHAR(80) NOT NULL DEFAULT 'General',
    amount DECIMAL(10, 2) NOT NULL,
    expense_date DATE NOT NULL,
    description TEXT,
    created_by INTEGER,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stock_movements (
    movement_id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    batch_id INTEGER,
    movement_type VARCHAR(30) NOT NULL,
    quantity INTEGER NOT NULL,
    reference_id INTEGER,
    movement_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    remarks TEXT,
    created_by INTEGER,
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS returns (
    return_id INTEGER PRIMARY KEY AUTOINCREMENT,
    return_type VARCHAR(20) NOT NULL,
    reference_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    reason TEXT,
    return_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS shop_settings (
    setting_id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_name VARCHAR(200) NOT NULL DEFAULT 'SHREE RAM KRUSHI SEVA KENDRA',
    tagline VARCHAR(255) DEFAULT 'Complete Agricultural Inputs & Solutions',
    address TEXT,
    phone VARCHAR(30),
    email VARCHAR(100),
    gst_number VARCHAR(30),
    invoice_prefix VARCHAR(20) NOT NULL DEFAULT 'SDK',
    default_gst_rate DECIMAL(5, 2) NOT NULL DEFAULT 5.00,
    expiry_alert_days INTEGER NOT NULL DEFAULT 30,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS activity_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action VARCHAR(100) NOT NULL,
    details TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS complaints (
    complaint_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,
    user_id INTEGER,
    category VARCHAR(80) NOT NULL DEFAULT 'General Inquiry',
    subject VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'Open',
    admin_reply TEXT,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);
"""


def init_db(app=None):
    config = app.config if app else current_app.config
    db_type = config.get("DB_TYPE", "sqlite").lower()

    if db_type == "mysql":
        # Ensure database exists first
        root_conn = pymysql.connect(
            host=config["MYSQL_HOST"],
            port=config["MYSQL_PORT"],
            user=config["MYSQL_USER"],
            password=config["MYSQL_PASSWORD"],
            charset="utf8mb4",
        )
        schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
        with open(schema_path, "r", encoding="utf-8") as f:
            sql_script = f.read()
        with root_conn.cursor() as cur:
            for stmt in sql_script.split(";"):
                stmt = stmt.strip()
                if stmt:
                    cur.execute(stmt)
        root_conn.commit()
        root_conn.close()
        conn = create_connection(config)
    else:
        conn = create_connection(config)
        conn._conn.executescript(SQLITE_SCHEMA)
        conn.commit()

    try:
        ensure_migrations(conn)
        seed_initial_data(conn)
        ensure_demo_farmer(conn)
    finally:
        conn.close()


def ensure_migrations(conn):
    if conn._db_type == "mysql":
        col = conn.execute("SHOW COLUMNS FROM users LIKE 'customer_id'").fetchone()
        if not col:
            conn.execute("ALTER TABLE users ADD COLUMN customer_id INT NULL AFTER role")
            conn.commit()
        pcol = conn.execute("SHOW COLUMNS FROM products LIKE 'image_path'").fetchone()
        if not pcol:
            conn.execute("ALTER TABLE products ADD COLUMN image_path VARCHAR(255) NULL AFTER min_stock")
            conn.commit()
    else:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "customer_id" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN customer_id INTEGER NULL")
            conn.commit()
        pcols = [r["name"] for r in conn.execute("PRAGMA table_info(products)").fetchall()]
        if "image_path" not in pcols:
            conn.execute("ALTER TABLE products ADD COLUMN image_path VARCHAR(255) NULL")
            conn.commit()

    # Backfill default images for seeded products if missing
    image_map = {
        "Urea (Neem Coated)": "images/products/urea.png",
        "DAP (18-46-0)": "images/products/dap.png",
        "NPK 19:19:19": "images/products/npk.png",
        "Paddy Seeds (Sona Masoori)": "images/products/paddy_seeds.png",
        "Maize Hybrid Seeds": "images/products/maize_seeds.png",
        "Chlorpyrifos Insecticide": "images/products/insecticide.png",
        "Carbendazim Fungicide": "images/products/fungicide.png",
        "Glyphosate Herbicide": "images/products/herbicide.png",
        "Battery Knapsack Sprayer 16L": "images/products/sprayer.png",
    }
    for pname, img_path in image_map.items():
        conn.execute(
            "UPDATE products SET image_path = ? WHERE product_name = ? AND (image_path IS NULL OR image_path = '')",
            (img_path, pname),
        )
    conn.commit()

    ensure_extended_catalog(conn)


def ensure_extended_catalog(conn):
    """Ensure all 6 categories have rich sample products with original images even on existing DBs."""
    cat_rows = conn.execute("SELECT category_id, category_name FROM categories").fetchall()
    if not cat_rows:
        return
    cat_map = {r["category_name"]: r["category_id"] for r in cat_rows}
    today = date.today()
    extra_products = [
        ("MOP (Muriate of Potash)", "Fertilizers", "IPL", "50 kg potassium fertilizer bag", 1480.00, 1650.00, 5.0, 45, "Bags", 10, "MOP-26A", today - timedelta(days=30), today + timedelta(days=500), "images/products/mop_potash.png"),
        ("Zinc Sulphate (33%)", "Fertilizers", "Aries Agro", "Micronutrient zinc 5 kg packet", 340.00, 420.00, 5.0, 35, "Packets", 8, "ZNC-26B", today - timedelta(days=20), today + timedelta(days=360), "images/products/zinc_sulphate.png"),
        ("Cotton Hybrid Seeds (Bt)", "Seeds", "Mahyco", "Bollgard II cotton seed 450g packet", 740.00, 860.00, 0.0, 50, "Packets", 10, "COT-26S", today - timedelta(days=15), today + timedelta(days=240), "images/products/cotton_seeds.png"),
        ("Soybean Seeds (JS-335)", "Seeds", "NSC", "High-germination soybean 30 kg bag", 2450.00, 2850.00, 0.0, 25, "Bags", 6, "SOY-26S", today - timedelta(days=20), today + timedelta(days=200), "images/products/soybean_seeds.png"),
        ("Imidacloprid 17.8% SL", "Pesticides", "Bayer", "Systemic sucking pest control 250ml", 310.00, 380.00, 18.0, 30, "Bottles", 8, "IMD-26P", today - timedelta(days=25), today + timedelta(days=320), "images/products/imidacloprid.png"),
        ("Mancozeb 75% WP Fungicide", "Pesticides", "UPL", "Broad-spectrum contact fungicide 1 kg", 430.00, 520.00, 18.0, 28, "Packets", 8, "MNC-26F", today - timedelta(days=30), today + timedelta(days=300), "images/products/mancozeb.png"),
        ("Pendimethalin 30% EC", "Herbicides", "BASF", "Pre-emergence selective weedicide 1L", 560.00, 680.00, 18.0, 20, "Bottles", 6, "PND-26H", today - timedelta(days=20), today + timedelta(days=350), "images/products/pendimethalin.png"),
        ("Paraquat Dichloride 24% SL", "Herbicides", "Syngenta", "Fast-acting contact herbicide 1L", 380.00, 460.00, 18.0, 24, "Bottles", 6, "PRQ-26H", today - timedelta(days=25), today + timedelta(days=340), "images/products/paraquat.png"),
        ("Vermicompost Organic Manure", "Organic Products", "Daneshwari Bio", "Enriched organic earthworm compost 50 kg", 250.00, 350.00, 0.0, 80, "Bags", 15, "VRM-26O", today - timedelta(days=10), today + timedelta(days=365), "images/products/vermicompost.png"),
        ("Neem Oil (1500 PPM)", "Organic Products", "Parry Agro", "Cold-pressed organic neem pesticide 1L", 390.00, 490.00, 5.0, 30, "Bottles", 8, "NEM-26O", today - timedelta(days=15), today + timedelta(days=365), "images/products/neem_oil.png"),
        ("Drip Irrigation Kit (1 Acre)", "Agricultural Equipment", "Jain Irrigation", "Inline drip lateral & fittings set", 10800.00, 12500.00, 12.0, 5, "Pieces", 2, "DRP-26E", today - timedelta(days=10), None, "images/products/drip_irrigation.png"),
        ("Manual Hand Sickle & Hoe Set", "Agricultural Equipment", "Tata Agrico", "Forged steel weeding & harvesting tools", 340.00, 450.00, 12.0, 25, "Pieces", 5, "TOL-26E", today - timedelta(days=10), None, "images/products/hand_tools.png"),
    ]
    added = False
    for pname, cname, comp, desc, pprice, sprice, gst, qty, unit, min_stk, bno, mfg, exp, img_path in extra_products:
        cid = cat_map.get(cname)
        if not cid:
            continue
        exists = conn.execute("SELECT product_id FROM products WHERE product_name = ?", (pname,)).fetchone()
        if exists:
            continue
        cur = conn.execute(
            """INSERT INTO products
               (category_id, product_name, company_name, description, purchase_price, selling_price, gst_rate, quantity, unit, min_stock, image_path)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (cid, pname, comp, desc, pprice, sprice, gst, qty, unit, min_stk, img_path),
        )
        pid = cur.lastrowid
        bcur = conn.execute(
            """INSERT INTO product_batches
               (product_id, batch_number, mfg_date, expiry_date, quantity, purchase_price)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (pid, bno, mfg.isoformat() if mfg else None, exp.isoformat() if exp else None, qty, pprice),
        )
        conn.execute(
            """INSERT INTO stock_movements
               (product_id, batch_id, movement_type, quantity, remarks, created_by)
               VALUES (?, ?, 'OPENING', ?, 'Initial opening stock', 1)""",
            (pid, bcur.lastrowid, qty),
        )
        added = True
    if added:
        conn.commit()


def ensure_demo_farmer(conn):
    farmer = conn.execute("SELECT user_id FROM users WHERE username = 'farmer'").fetchone()
    if not farmer:
        cust = conn.execute("SELECT customer_id, customer_name, phone FROM customers ORDER BY customer_id ASC LIMIT 1").fetchone()
        if cust:
            conn.execute(
                """INSERT INTO users (username, full_name, password, role, customer_id, email, phone)
                   VALUES (?, ?, ?, 'farmer', ?, ?, ?)""",
                (
                    "farmer",
                    cust["customer_name"],
                    generate_password_hash("farmer123"),
                    cust["customer_id"],
                    "farmer@daneshwariagro.in",
                    cust["phone"],
                ),
            )
            conn.commit()


def seed_initial_data(conn):
    existing = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
    if existing and existing["cnt"] > 0:
        return

    # 1. Users
    conn.execute(
        """INSERT INTO users (username, full_name, password, role, email, phone)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            "admin",
            "Shop Owner (Admin)",
            generate_password_hash("admin123"),
            "admin",
            "admin@daneshwariagro.in",
            "9876543210",
        ),
    )
    conn.execute(
        """INSERT INTO users (username, full_name, password, role, email, phone)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            "staff",
            "Billing Staff",
            generate_password_hash("staff123"),
            "staff",
            "staff@daneshwariagro.in",
            "9876543211",
        ),
    )

    # 2. Shop Settings
    conn.execute(
        """INSERT INTO shop_settings
           (shop_name, tagline, address, phone, email, gst_number, invoice_prefix, default_gst_rate, expiry_alert_days)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "SHREE RAM KRUSHI SEVA KENDRA",
            "Quality Seeds, Fertilizers & Crop Protection",
            "Beeralingeshwar Near Temple, Kanameshwar - 585325, Tq: Yadrami, Dist: Kalaburgi",
            "+91 9880582197",
            "contact@daneshwariagro.in",
            "29ABCDE1234F1Z5",
            "SDK",
            5.00,
            30,
        ),
    )

    # 3. Categories
    categories = [
        ("Fertilizers", "Urea, DAP, NPK, Potash and micronutrients"),
        ("Seeds", "High-yield paddy, maize, wheat, cotton and vegetable seeds"),
        ("Pesticides", "Insecticides and fungicides for crop protection"),
        ("Herbicides", "Pre-emergence and post-emergence weed control"),
        ("Organic Products", "Bio-fertilizers, vermicompost and neem products"),
        ("Agricultural Equipment", "Knapsack sprayers, tools and irrigation accessories"),
    ]
    for name, desc in categories:
        conn.execute(
            "INSERT INTO categories (category_name, description) VALUES (?, ?)",
            (name, desc),
        )

    cat_rows = conn.execute("SELECT category_id, category_name FROM categories").fetchall()
    cat_map = {r["category_name"]: r["category_id"] for r in cat_rows}

    # 4. Products + Batches
    today = date.today()
    products_data = [
        ("Urea (Neem Coated)", cat_map["Fertilizers"], "IFFCO", "45 kg nitrogen fertilizer bag", 250.00, 300.00, 5.0, 100, "Bags", 15, "UREA-26A", today - timedelta(days=60), today + timedelta(days=540), "images/products/urea.png"),
        ("DAP (18-46-0)", cat_map["Fertilizers"], "Coromandel", "50 kg Di-ammonium Phosphate", 1250.00, 1400.00, 5.0, 50, "Bags", 10, "DAP-26B", today - timedelta(days=45), today + timedelta(days=500), "images/products/dap.png"),
        ("NPK 19:19:19", cat_map["Fertilizers"], "Mahadhan", "Water-soluble balanced NPK", 420.00, 500.00, 5.0, 60, "Bags", 12, "NPK-26C", today - timedelta(days=30), today + timedelta(days=450), "images/products/npk.png"),
        ("Paddy Seeds (Sona Masoori)", cat_map["Seeds"], "Mahyco", "High-yielding paddy seed 10kg", 650.00, 800.00, 0.0, 40, "Bags", 10, "PAD-26S", today - timedelta(days=20), today + timedelta(days=240), "images/products/paddy_seeds.png"),
        ("Maize Hybrid Seeds", cat_map["Seeds"], "Pioneer", "Hybrid maize seed packet 5kg", 480.00, 600.00, 0.0, 30, "Packets", 8, "MAZ-26M", today - timedelta(days=25), today + timedelta(days=210), "images/products/maize_seeds.png"),
        ("Chlorpyrifos Insecticide", cat_map["Pesticides"], "Syngenta", "Broad-spectrum crop insecticide 1L", 370.00, 450.00, 18.0, 25, "Bottles", 8, "INS-26P", today - timedelta(days=90), today + timedelta(days=18), "images/products/insecticide.png"),
        ("Carbendazim Fungicide", cat_map["Pesticides"], "Bayer", "Systemic fungicide 500g", 280.00, 350.00, 18.0, 6, "Packets", 10, "FUN-26F", today - timedelta(days=70), today + timedelta(days=180), "images/products/fungicide.png"),
        ("Glyphosate Herbicide", cat_map["Herbicides"], "UPL", "Non-selective weedicide 1L", 340.00, 420.00, 18.0, 22, "Bottles", 6, "HRB-26H", today - timedelta(days=40), today + timedelta(days=300), "images/products/herbicide.png"),
        ("Battery Knapsack Sprayer 16L", cat_map["Agricultural Equipment"], "Aspee", "12V rechargeable agricultural sprayer", 2400.00, 2950.00, 12.0, 8, "Pieces", 3, "EQP-26E", today - timedelta(days=15), None, "images/products/sprayer.png"),
    ]

    for pname, cid, comp, desc, pprice, sprice, gst, qty, unit, min_stk, bno, mfg, exp, img_path in products_data:
        cur = conn.execute(
            """INSERT INTO products
               (category_id, product_name, company_name, description, purchase_price, selling_price, gst_rate, quantity, unit, min_stock, image_path)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (cid, pname, comp, desc, pprice, sprice, gst, qty, unit, min_stk, img_path),
        )
        pid = cur.lastrowid
        bcur = conn.execute(
            """INSERT INTO product_batches
               (product_id, batch_number, mfg_date, expiry_date, quantity, purchase_price)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (pid, bno, mfg.isoformat() if mfg else None, exp.isoformat() if exp else None, qty, pprice),
        )
        conn.execute(
            """INSERT INTO stock_movements
               (product_id, batch_id, movement_type, quantity, remarks, created_by)
               VALUES (?, ?, 'OPENING', ?, 'Initial opening stock', 1)""",
            (pid, bcur.lastrowid, qty),
        )

    # 5. Suppliers
    conn.execute(
        """INSERT INTO suppliers (supplier_name, company_name, phone, email, address, gst_number)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ("Ramesh Patil", "Kaveri Agro Distributors", "9845011223", "sales@kaveriagro.in", "APMC Yard, Hubballi", "29AABCK1234M1Z2"),
    )
    conn.execute(
        """INSERT INTO suppliers (supplier_name, company_name, phone, email, address, gst_number)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ("Suresh Kulkarni", "GreenGrow Crop Sciences", "9845099887", "orders@greengrow.in", "Industrial Estate, Dharwad", "29AADCG5678N1Z9"),
    )

    # 6. Customers (Farmers)
    conn.execute(
        """INSERT INTO customers (customer_name, phone, village, address)
           VALUES (?, ?, ?, ?)""",
        ("Basavaraj Gowda", "9900112233", "Annigeri", "Near Gram Panchayat, Annigeri"),
    )
    conn.execute(
        """INSERT INTO users (username, full_name, password, role, customer_id, email, phone)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            "farmer",
            "Basavaraj Gowda",
            generate_password_hash("farmer123"),
            "farmer",
            1,
            "farmer@daneshwariagro.in",
            "9900112233",
        ),
    )
    conn.execute(
        """INSERT INTO customers (customer_name, phone, village, address)
           VALUES (?, ?, ?, ?)""",
        ("Mallikarjun Desai", "9900445566", "Navalgund", "Plot 12, Navalgund"),
    )
    conn.execute(
        """INSERT INTO customers (customer_name, phone, village, address)
           VALUES (?, ?, ?, ?)""",
        ("Shivanna Doddamani", "9900778899", "Kundgol", "Main Street, Kundgol"),
    )

    # 7. Sample Sale (with partial payment for Udhar demo)
    sale_cur = conn.execute(
        """INSERT INTO sales
           (customer_id, invoice_number, sale_date, subtotal, discount, tax_amount, total_amount, paid_amount, payment_method, payment_status, created_by)
           VALUES (1, 'SDK-001', ?, 3000.00, 0.00, 150.00, 3150.00, 2000.00, 'Cash', 'Partial', 1)""",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),),
    )
    sid = sale_cur.lastrowid
    conn.execute(
        """INSERT INTO sale_items (sale_id, product_id, quantity, purchase_price, selling_price, gst_rate, tax_amount, subtotal)
           VALUES (?, 1, 2, 250.00, 300.00, 5.0, 30.00, 600.00)""",
        (sid,),
    )
    conn.execute(
        """INSERT INTO sale_items (sale_id, product_id, quantity, purchase_price, selling_price, gst_rate, tax_amount, subtotal)
           VALUES (?, 2, 1, 1250.00, 1400.00, 5.0, 70.00, 1400.00)""",
        (sid,),
    )
    conn.execute(
        """INSERT INTO sale_items (sale_id, product_id, quantity, purchase_price, selling_price, gst_rate, tax_amount, subtotal)
           VALUES (?, 3, 2, 420.00, 500.00, 5.0, 50.00, 1000.00)""",
        (sid,),
    )
    conn.execute(
        """INSERT INTO payments (sale_id, customer_id, amount, payment_method, reference_number, notes, recorded_by)
           VALUES (?, 1, 2000.00, 'Cash', 'RCPT-001', 'Initial advance payment', 1)""",
        (sid,),
    )

    # 8. Sample Expenses
    conn.execute(
        """INSERT INTO expenses (expense_name, category, amount, expense_date, description, created_by)
           VALUES ('Shop Monthly Rent', 'Rent', 8000.00, ?, 'Monthly shop rent', 1)""",
        (today.isoformat(),),
    )
    conn.execute(
        """INSERT INTO expenses (expense_name, category, amount, expense_date, description, created_by)
           VALUES ('Fertilizer Transport', 'Transportation', 1200.00, ?, 'Lorry unloading charges', 1)""",
        (today.isoformat(),),
    )

    conn.commit()
