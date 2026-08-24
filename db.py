import sqlite3
import os
from werkzeug.security import generate_password_hash
import config

def get_db_connection():
    """Establishes a thread-safe connection to the SQLite database with row factory enabled."""
    conn = sqlite3.connect(config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    """Initializes the database schema and seeds default administrative & catalog data."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Enable write-ahead logging for high concurrency and speed in busy stores
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.Error:
        pass

    # Create Tables
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT CHECK(role IN ('admin', 'cashier')) NOT NULL,
        full_name TEXT NOT NULL,
        status TEXT DEFAULT 'active',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS suppliers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT,
        email TEXT,
        address TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        barcode TEXT UNIQUE,
        name TEXT NOT NULL,
        brand TEXT NOT NULL,
        category TEXT NOT NULL,
        bottle_size TEXT CHECK(bottle_size IN ('90ml', '180ml', '375ml', '500ml', '650ml', '750ml', '1L', 'Other')) NOT NULL,
        purchase_price REAL NOT NULL,
        selling_price REAL NOT NULL,
        gst_percent REAL DEFAULT 18.0,
        stock INTEGER DEFAULT 0,
        low_stock_threshold INTEGER DEFAULT 10,
        supplier_id INTEGER,
        status TEXT DEFAULT 'active',
        FOREIGN KEY(supplier_id) REFERENCES suppliers(id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_no TEXT UNIQUE NOT NULL,
        user_id INTEGER NOT NULL,
        customer_phone TEXT,
        subtotal REAL NOT NULL,
        tax_amount REAL NOT NULL,
        total_amount REAL NOT NULL,
        payment_method TEXT CHECK(payment_method IN ('cash', 'upi', 'card', 'mixed')) NOT NULL,
        cash_received REAL DEFAULT 0,
        cash_change REAL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'completed',
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sale_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        gst_percent REAL NOT NULL,
        total_amount REAL NOT NULL,
        FOREIGN KEY(sale_id) REFERENCES sales(id),
        FOREIGN KEY(product_id) REFERENCES products(id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stock_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        type TEXT CHECK(type IN ('purchase', 'sale', 'damaged', 'refund', 'adjustment')) NOT NULL,
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(product_id) REFERENCES products(id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS activity_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        details TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT NOT NULL,
        amount REAL NOT NULL,
        description TEXT,
        date TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pending_notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT CHECK(type IN ('sms', 'whatsapp', 'telegram', 'email')) NOT NULL,
        recipient TEXT NOT NULL,
        message TEXT NOT NULL,
        attempts INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS notification_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT NOT NULL,
        recipient TEXT NOT NULL,
        message TEXT NOT NULL,
        status TEXT CHECK(status IN ('sent', 'failed')) NOT NULL,
        error_msg TEXT,
        sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.commit()

    # Seed Default Settings
    default_settings = [
        ('shop_name', 'Sri Manjunatha Wines'),
        ('shop_address', 'No. 45, Outer Ring Road, Indiranagar, Bengaluru, Karnataka - 560038'),
        ('shop_phone', '+91 98450 12345'),
        ('shop_gstin', '29AAAAA1111A1Z1'),  # 29 is Karnataka state code
        ('low_stock_alert', '10'),
        ('receipt_footer', 'Thank you for your patronage! Visit again.'),
        ('currency', '₹'),
        ('enable_loyalty', 'true'),
        ('loyalty_rate', '1.0'), # 1% cashback as loyalty points
        ('tax_rate', '18.0'),
        ('notify_sms_enabled', 'false'),
        ('notify_whatsapp_enabled', 'false'),
        ('notify_telegram_enabled', 'false'),
        ('notify_email_enabled', 'false'),
        ('telegram_bot_token', ''),
        ('telegram_chat_id', ''),
        ('twilio_sid', ''),
        ('twilio_auth_token', ''),
        ('twilio_phone', ''),
        ('notify_sms_recipients', ''),
        ('notify_whatsapp_recipients', ''),
        ('sms_provider', 'fast2sms'),
        ('sms_api_key', ''),
        ('smtp_server', 'smtp.gmail.com'),
        ('smtp_port', '587'),
        ('smtp_user', ''),
        ('smtp_password', ''),
        ('admin_email', ''),
        ('report_time', '22:00'),
        ('sales_target_alert', '50000'),
        ('last_daily_report_date', ''),
        ('receipt_recipient_mobile', ''),
        ('receipt_send_sms_enabled', 'false'),
        ('receipt_send_whatsapp_enabled', 'false')
    ]
    for key, val in default_settings:
        cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, val))
    
    conn.commit()

    # Seed Default Users
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        admin_pwd = generate_password_hash("admin123")
        cashier_pwd = generate_password_hash("cashier123")
        cursor.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
                       ('admin', admin_pwd, 'admin', 'Store Administrator'))
        cursor.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
                       ('cashier', cashier_pwd, 'cashier', 'Senior Cashier'))
        conn.commit()

    # Seed Default Suppliers
    cursor.execute("SELECT COUNT(*) FROM suppliers")
    if cursor.fetchone()[0] == 0:
        suppliers_data = [
            ('Karnataka State Beverages Corp Ltd (KSBCL)', '+91 80 2226 7241', 'info@ksbcl.com', 'KSBCL Depot, Bengaluru North'),
            ('United Breweries Group', '+91 80 3985 5000', 'orders@ubmail.com', 'UB City, Vittal Mallya Road, Bengaluru'),
            ('Diageo India / USL', '+91 80 2221 0705', 'support@diageo.in', 'Richmond Road, Bengaluru')
        ]
        cursor.executemany("INSERT INTO suppliers (name, phone, email, address) VALUES (?, ?, ?, ?)", suppliers_data)
        conn.commit()

    # Seed Sample Products (Realistic Karnataka Liquor Catalog)
    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] == 0:
        # Supplier 1 is KSBCL, Supplier 2 is UB, Supplier 3 is Diageo
        # Format: Barcode, Name, Brand, Category, Size, Purchase_price, Selling_price, GST, Stock, Low_stock, Supplier_id
        sample_products = [
            # Beer (650ml / 500ml)
            ('8901058002316', 'Kingfisher Premium Beer', 'Kingfisher', 'Beer', '650ml', 110.0, 160.0, 18.0, 120, 15, 2),
            ('8901058002323', 'Kingfisher Strong Beer', 'Kingfisher', 'Beer', '650ml', 120.0, 175.0, 18.0, 180, 20, 2),
            ('8901058005416', 'Kingfisher Ultra Premium', 'Kingfisher', 'Beer', '650ml', 150.0, 210.0, 18.0, 80, 10, 2),
            ('8901524210351', 'Tuborg Strong Beer', 'Tuborg', 'Beer', '650ml', 115.0, 170.0, 18.0, 100, 15, 1),
            ('8901193303102', 'Budweiser Premium Beer Can', 'Budweiser', 'Beer', '500ml', 110.0, 150.0, 18.0, 150, 15, 1),
            
            # Whisky (180ml - quarter, 375ml - half, 750ml - full)
            ('8901060005121', 'McDowell\'s No.1 Reserve Whisky', 'McDowell\'s', 'Whisky', '750ml', 420.0, 560.0, 18.0, 45, 8, 3),
            ('8901060005122', 'McDowell\'s No.1 Reserve Whisky Quarter', 'McDowell\'s', 'Whisky', '180ml', 105.0, 145.0, 18.0, 240, 25, 3),
            ('8901060005123', 'McDowell\'s No.1 Reserve Whisky Half', 'McDowell\'s', 'Whisky', '375ml', 210.0, 285.0, 18.0, 95, 10, 3),
            
            ('8901060010217', 'Imperial Blue Select Whisky', 'Imperial Blue', 'Whisky', '750ml', 380.0, 520.0, 18.0, 60, 8, 1),
            ('8901060010218', 'Imperial Blue Select Whisky Quarter', 'Imperial Blue', 'Whisky', '180ml', 95.0, 135.0, 18.0, 300, 30, 1),
            ('8901060010219', 'Imperial Blue Select Whisky Half', 'Imperial Blue', 'Whisky', '375ml', 190.0, 265.0, 18.0, 120, 12, 1),
            
            ('8901168923052', 'Royal Stag Superior Whisky', 'Royal Stag', 'Whisky', '750ml', 430.0, 580.0, 18.0, 50, 8, 1),
            ('8901168923053', 'Royal Stag Superior Whisky Quarter', 'Royal Stag', 'Whisky', '180ml', 110.0, 150.0, 18.0, 250, 25, 1),
            
            ('8901060020056', 'Signature Rare Aged Whisky', 'Signature', 'Whisky', '750ml', 650.0, 890.0, 18.0, 30, 5, 3),
            ('8901060025112', 'Blenders Pride Premium Whisky', 'Blenders Pride', 'Whisky', '750ml', 720.0, 980.0, 18.0, 40, 5, 1),
            
            # Premium/Single Malts
            ('8908000543021', 'Amrut Single Malt Indian Whisky', 'Amrut', 'Whisky', '750ml', 2800.0, 3900.0, 18.0, 15, 3, 1),
            ('5000267014207', 'Johnnie Walker Black Label 12 Yrs', 'Johnnie Walker', 'Whisky', '750ml', 3100.0, 4200.0, 18.0, 20, 3, 3),
            
            # Rum (Old Monk is absolute royalty in Karnataka!)
            ('8901131110038', 'Old Monk XXX Rum Very Old Vatted', 'Old Monk', 'Rum', '750ml', 310.0, 450.0, 18.0, 90, 10, 1),
            ('8901131110039', 'Old Monk XXX Rum Quarter', 'Old Monk', 'Rum', '180ml', 80.0, 120.0, 18.0, 400, 40, 1),
            ('8901131110040', 'Old Monk XXX Rum Half', 'Old Monk', 'Rum', '375ml', 160.0, 230.0, 18.0, 150, 15, 1),
            ('8901243003052', 'Bacardi Carta Blanca Superior White Rum', 'Bacardi', 'Rum', '750ml', 680.0, 950.0, 18.0, 25, 5, 1),
            
            # Brandy
            ('8901062002104', 'Mansion House French Brandy', 'Mansion House', 'Brandy', '750ml', 460.0, 620.0, 18.0, 50, 8, 1),
            ('8901062002105', 'Mansion House Brandy Quarter', 'Mansion House', 'Brandy', '180ml', 120.0, 160.0, 18.0, 200, 20, 1),
            ('8906029960212', 'Morpheus XO Premium Brandy', 'Morpheus', 'Brandy', '750ml', 750.0, 1050.0, 18.0, 25, 5, 1),
            
            # Vodka
            ('8902004005018', 'Magic Moments Remix Smooth Vodka', 'Magic Moments', 'Vodka', '750ml', 420.0, 580.0, 18.0, 40, 6, 1),
            ('8902004005019', 'Magic Moments Vodka Quarter', 'Magic Moments', 'Vodka', '180ml', 110.0, 155.0, 18.0, 150, 15, 1),
            ('8901060040566', 'Smirnoff Triple Distilled Vodka', 'Smirnoff', 'Vodka', '750ml', 650.0, 890.0, 18.0, 30, 5, 3)
        ]
        
        cursor.executemany("""
        INSERT INTO products (barcode, name, brand, category, bottle_size, purchase_price, selling_price, gst_percent, stock, low_stock_threshold, supplier_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_products)
        
        conn.commit()

        # Seed initial stock history logs
        cursor.execute("SELECT id, stock FROM products")
        prods = cursor.fetchall()
        for pid, stk in prods:
            cursor.execute("INSERT INTO stock_history (product_id, quantity, type, notes) VALUES (?, ?, 'purchase', 'Initial inventory seed')", (pid, stk))
        conn.commit()

    conn.close()

if __name__ == '__main__':
    init_db()
    print("Database initialized successfully!")
