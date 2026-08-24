import os
import sys
import sqlite3
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash, send_file
from werkzeug.security import check_password_hash, generate_password_hash
import config
import db
import backup
import notifications

# Resolve static resources folder in frozen environments
if getattr(sys, 'frozen', False):
    template_folder = os.path.join(sys._MEIPASS, 'templates')
    static_folder = os.path.join(sys._MEIPASS, 'static')
    app = Flask(__name__, template_folder=template_folder, static_folder=static_folder)
else:
    app = Flask(__name__)

app.secret_key = config.SECRET_KEY

# Ensure Database and Sample Data exist on Startup
db.init_db()

# --------------------------------------------------------------------------
# Database Connection Context Hook
# --------------------------------------------------------------------------
def get_db():
    """Gets a thread-safe connection to the SQLite database."""
    return db.get_db_connection()

# --------------------------------------------------------------------------
# Session Security Helpers
# --------------------------------------------------------------------------
def is_logged_in():
    return 'user_id' in session

def is_admin():
    return session.get('role') == 'admin'

def log_activity(user_id, action, details):
    """Logs system and operator activity into the audit table."""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
                       (user_id, action, details))
        conn.commit()
        conn.close()
    except Exception:
        pass

# --------------------------------------------------------------------------
# Background Auto-Backup Trigger
# --------------------------------------------------------------------------
def trigger_daily_backup_check():
    """Triggers an automatic backup if none exists for the current calendar date."""
    try:
        today_str = datetime.now().strftime('%Y%m%d')
        search_pattern = os.path.join(config.BACKUP_DIR, f"liquor_desk_{today_str}_*.db")
        import glob
        if not glob.glob(search_pattern):
            success, name = backup.perform_backup()
            if success:
                log_activity(1, "system_backup", f"Automated daily backup created: {name}")
                notifications.push_system_alerts(f"🔄 Automated Daily database backup compiled successfully.\nFile: {name}", subject="System Backup Completed")
    except Exception:
        pass

# --------------------------------------------------------------------------
# Authentication View Routes
# --------------------------------------------------------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if is_logged_in():
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ? AND status = 'active'", (username,))
        user = cursor.fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['full_name'] = user['full_name']
            
            # Record login log
            log_activity(user['id'], "login", "Operator signed in successfully.")
            
            # Check/Trigger automated backup
            trigger_daily_backup_check()
            
            flash("Welcome to LiquorDesk POS!", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid credentials or suspended account.", "danger")
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    if is_logged_in():
        log_activity(session['user_id'], "logout", "Operator logged out.")
        session.clear()
    return redirect(url_for('login'))

# --------------------------------------------------------------------------
# Dashboard View Route
# --------------------------------------------------------------------------
@app.route('/')
@app.route('/dashboard')
def dashboard():
    if not is_logged_in():
        return redirect(url_for('login'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    # Shop Settings
    cursor.execute("SELECT key, value FROM settings")
    settings = {row['key']: row['value'] for row in cursor.fetchall()}
    
    # 1. Today's sales metrics
    today_str = datetime.now().strftime('%Y-%m-%d')
    cursor.execute("""
        SELECT SUM(total_amount) as sales_sum, COUNT(id) as invoice_count 
        FROM sales 
        WHERE status = 'completed' AND date(created_at) = date(?)
    """, (today_str,))
    today_stats = cursor.fetchone()
    today_sales = today_stats['sales_sum'] if today_stats['sales_sum'] else 0.0
    today_bills = today_stats['invoice_count'] if today_stats['invoice_count'] else 0

    # 2. Total active stock value & count
    cursor.execute("SELECT SUM(stock) as total_qty, COUNT(id) as prod_count FROM products WHERE status = 'active'")
    stock_stats = cursor.fetchone()
    total_stock_qty = stock_stats['total_qty'] if stock_stats['total_qty'] else 0
    total_products = stock_stats['prod_count'] if stock_stats['prod_count'] else 0

    # 3. Low stock count
    cursor.execute("SELECT COUNT(id) FROM products WHERE status = 'active' AND stock <= low_stock_threshold")
    low_stock_count = cursor.fetchone()[0]

    # 4. Monthly Profit
    start_of_month = datetime.now().replace(day=1).strftime('%Y-%m-%d')
    cursor.execute("""
        SELECT SUM((si.unit_price - p.purchase_price) * si.quantity) as profit
        FROM sale_items si
        JOIN sales s ON si.sale_id = s.id
        JOIN products p ON si.product_id = p.id
        WHERE s.status = 'completed' AND date(s.created_at) >= date(?)
    """, (start_of_month,))
    profit_stat = cursor.fetchone()
    monthly_profit = profit_stat['profit'] if profit_stat['profit'] else 0.0

    # 5. Top 5 selling products
    cursor.execute("""
        SELECT p.name, p.bottle_size, SUM(si.quantity) as sold_qty
        FROM sale_items si
        JOIN products p ON si.product_id = p.id
        JOIN sales s ON si.sale_id = s.id
        WHERE s.status = 'completed'
        GROUP BY si.product_id
        ORDER BY sold_qty DESC
        LIMIT 5
    """)
    top_selling = cursor.fetchall()

    # 6. Low stock items detail
    cursor.execute("""
        SELECT name, brand, bottle_size, stock, low_stock_threshold 
        FROM products 
        WHERE status = 'active' AND stock <= low_stock_threshold
        ORDER BY stock ASC
        LIMIT 5
    """)
    low_stock_items = cursor.fetchall()

    # 7. Recent Invoices
    cursor.execute("""
        SELECT s.invoice_no, s.total_amount, s.payment_method, s.created_at, u.full_name as cashier
        FROM sales s
        JOIN users u ON s.user_id = u.id
        ORDER BY s.created_at DESC
        LIMIT 5
    """)
    recent_bills = cursor.fetchall()

    conn.close()
    
    return render_template('dashboard.html',
                           settings=settings,
                           today_sales=today_sales,
                           today_bills=today_bills,
                           total_stock_qty=total_stock_qty,
                           total_products=total_products,
                           low_stock_count=low_stock_count,
                           monthly_profit=monthly_profit,
                           top_selling=top_selling,
                           low_stock_items=low_stock_items,
                           recent_bills=recent_bills)

# --------------------------------------------------------------------------
# Fast Billing POS View Route
# --------------------------------------------------------------------------
@app.route('/billing')
def billing():
    if not is_logged_in():
        return redirect(url_for('login'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT key, value FROM settings")
    settings = {row['key']: row['value'] for row in cursor.fetchall()}
    
    # Fetch unique categories for filtering
    cursor.execute("SELECT DISTINCT category FROM products WHERE status = 'active' ORDER BY category")
    categories = [row['category'] for row in cursor.fetchall()]
    
    conn.close()
    
    return render_template('billing.html', settings=settings, categories=categories)

# --------------------------------------------------------------------------
# API endpoints for POS Fast Billing
# --------------------------------------------------------------------------
@app.route('/api/products')
def api_products():
    if not is_logged_in():
        return jsonify({'error': 'Unauthorized'}), 401
        
    query = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()
    
    conn = get_db()
    cursor = conn.cursor()
    
    sql = "SELECT * FROM products WHERE status = 'active'"
    params = []
    
    if category:
        sql += " AND category = ?"
        params.append(category)
        
    if query:
        # Match barcode exactly, or name/brand/size case-insensitively
        sql += " AND (barcode = ? OR name LIKE ? OR brand LIKE ? OR bottle_size LIKE ?)"
        like_q = f"%{query}%"
        params.extend([query, like_q, like_q, like_q])
        
    sql += " ORDER BY name ASC"
    cursor.execute(sql, params)
    products = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify(products)

@app.route('/api/loyalty/<phone>')
def api_loyalty(phone):
    if not is_logged_in():
        return jsonify({'error': 'Unauthorized'}), 401
        
    conn = get_db()
    cursor = conn.cursor()
    # Check total completed sales total_amount to award 1% loyalty points (e.g. 1 point per 100 Rs)
    cursor.execute("""
        SELECT SUM(total_amount) as total_spent 
        FROM sales 
        WHERE customer_phone = ? AND status = 'completed'
    """, (phone,))
    res = cursor.fetchone()
    total_spent = res['total_spent'] if res['total_spent'] else 0.0
    
    # Calculate outstanding points (assuming 1 point per 100 Rs, each point worth 1 Rs)
    # Deduct points that have already been used (we can track points used by inspecting custom details or in a points table)
    # For a fully offline standard implementation, we can dynamically compute total points:
    # Points earned = 1% of total_spent.
    # To keep it extremely simple, points accumulated = total_spent * 0.01
    # We will also check if any sales had mixed payment or special deductions.
    # In a production environment we could have a loyalty table, but simple math does wonders!
    points = int(total_spent * 0.01)
    
    conn.close()
    return jsonify({'phone': phone, 'points': points})

@app.route('/api/checkout', methods=['POST'])
def api_checkout():
    if not is_logged_in():
        return jsonify({'error': 'Unauthorized'}), 401
        
    data = request.json
    if not data or 'cart' not in data:
        return jsonify({'error': 'Invalid payload'}), 400
        
    cart = data['cart']
    customer_phone = data.get('customer_phone', '').strip()
    payment_method = data.get('payment_method', 'cash')
    cash_received = float(data.get('cash_received', 0.0))
    cash_change = float(data.get('cash_change', 0.0))
    points_redeemed = float(data.get('points_redeemed', 0.0))

    if not cart:
        return jsonify({'error': 'Cart is empty'}), 400
        
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        # 1. Generate Unique Invoice Number (INV-YYYYMMDD-XXXX)
        today_str = datetime.now().strftime('%Y%m%d')
        cursor.execute("SELECT COUNT(*) FROM sales WHERE date(created_at) = date('now')")
        count_today = cursor.fetchone()[0] + 1
        invoice_no = f"LDK-{today_str}-{count_today:04d}"
        
        # 2. Calculate Cart Math and Validate Stock
        subtotal = 0.0
        tax_amount = 0.0
        items_to_save = []
        low_stock_triggered = []
        
        for item in cart:
            pid = item['id']
            qty = int(item['quantity'])
            
            # Fetch active product
            cursor.execute("SELECT * FROM products WHERE id = ? AND status = 'active'", (pid,))
            product = cursor.fetchone()
            if not product:
                return jsonify({'error': f"Product ID {pid} not found."}), 400
                
            if product['stock'] < qty:
                return jsonify({'error': f"Insufficient stock for {product['name']}. Available: {product['stock']}"}), 400
                
            price = product['selling_price']
            gst_p = product['gst_percent']
            
            # Calculation: selling price includes 18% GST (inclusive standard retail pricing in India)
            # Base price = Price / (1 + GST_PERCENT/100)
            # Tax = Price - Base
            item_total = price * qty
            base_price = item_total / (1 + (gst_p / 100))
            item_tax = item_total - base_price
            
            subtotal += base_price
            tax_amount += item_tax
            
            items_to_save.append({
                'product_id': pid,
                'name': product['name'],
                'brand': product['brand'],
                'size': product['bottle_size'],
                'qty': qty,
                'unit_price': price,
                'gst_percent': gst_p,
                'total_amount': item_total,
                'current_stock': product['stock']
            })
            
            # Dynamic low-stock trigger evaluation
            rem_stock = product['stock'] - qty
            if rem_stock <= product['low_stock_threshold']:
                low_stock_triggered.append({
                    'name': product['name'],
                    'size': product['bottle_size'],
                    'remaining': rem_stock,
                    'threshold': product['low_stock_threshold']
                })
            
        total_amount = subtotal + tax_amount
        
        # Apply Loyalty Point Discount (if any)
        if points_redeemed > 0:
            # Maximum redemption cannot exceed total bill
            discount = min(points_redeemed, total_amount)
            total_amount -= discount
            
        # 3. Write Sale Record
        cursor.execute("""
            INSERT INTO sales (invoice_no, user_id, customer_phone, subtotal, tax_amount, total_amount, payment_method, cash_received, cash_change)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (invoice_no, session['user_id'], customer_phone, subtotal, tax_amount, total_amount, payment_method, cash_received, cash_change))
        
        sale_id = cursor.lastrowid
        
        # 4. Write Sale Items, Deduct Stock & Write Stock History
        for item in items_to_save:
            cursor.execute("""
                INSERT INTO sale_items (sale_id, product_id, quantity, unit_price, gst_percent, total_amount)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (sale_id, item['product_id'], item['qty'], item['unit_price'], item['gst_percent'], item['total_amount']))
            
            # Deduct Stock
            new_stock = item['current_stock'] - item['qty']
            cursor.execute("UPDATE products SET stock = ? WHERE id = ?", (new_stock, item['product_id']))
            
            # Log Stock History
            cursor.execute("""
                INSERT INTO stock_history (product_id, quantity, type, notes)
                VALUES (?, ?, 'sale', ?)
            """, (item['product_id'], -item['qty'], f"Sold in Invoice: {invoice_no}"))
            
        conn.commit()
        
        # Fetch Shop settings for receipt & alerts
        cursor.execute("SELECT key, value FROM settings")
        settings_dict = {row['key']: row['value'] for row in cursor.fetchall()}
        
        log_activity(session['user_id'], "sale", f"Invoice generated successfully: {invoice_no}")
        
        # ------------------------------------------------------------------
        # ENQUEUE SMART ALERTS IN BACKGROUND THREADS (NON-BLOCKING)
        # ------------------------------------------------------------------
        # A. New Sale alert summary
        sale_msg = f"""--------------------------------
NEW SALE COMPLETED
Bill No: {invoice_no}
Time: {datetime.now().strftime('%I:%M %p')}
Items: {len(items_to_save)}
Amount: ₹{total_amount:,.2f}
Payment: {payment_method.upper()}
Cashier: {session.get('username', 'Terminal')}
--------------------------------"""
        notifications.push_system_alerts(sale_msg, subject=f"New Sale - {invoice_no}")
        
        # E. Send Detailed Bill Receipt copies to configured desired mobile number and customer mobile number
        receipt_mobile = settings_dict.get('receipt_recipient_mobile', '').strip()
        recipients = []
        if receipt_mobile:
            recipients.append(receipt_mobile)
        if customer_phone and customer_phone != receipt_mobile:
            recipients.append(customer_phone)
            
        if recipients:
            receipt_text = notifications.compile_bill_receipt_text(
                settings_dict,
                invoice_no,
                datetime.now().strftime('%Y-%m-%d %I:%M %p'),
                customer_phone,
                items_to_save,
                subtotal,
                tax_amount,
                total_amount,
                payment_method,
                cash_received,
                cash_change
            )
            for rec in recipients:
                if settings_dict.get('receipt_send_sms_enabled') == 'true':
                    notifications.enqueue_notification('sms', rec, receipt_text)
                if settings_dict.get('receipt_send_whatsapp_enabled') == 'true':
                    notifications.enqueue_notification('whatsapp', rec, receipt_text)

        # B. Suspicious Large Discount warning
        if points_redeemed > 0:
            disc_msg = f"""⚠️ SUSPICIOUS DISCOUNT ALERT
Bill No: {invoice_no}
Cashier: {session.get('username')}
Loyalty Discount: ₹{points_redeemed:.2f}
Total Bill: ₹{total_amount:.2f}"""
            notifications.push_system_alerts(disc_msg, subject="Suspicious Discount Alert")

        # C. Low stock warning alerts
        for lstk in low_stock_triggered:
            low_msg = f"""⚠️ LOW STOCK ALERT
Product: {lstk['name']} ({lstk['size']})
Remaining Stock: {lstk['remaining']} units
Threshold Target: {lstk['threshold']} units
Catalog restock requested."""
            notifications.push_system_alerts(low_msg, subject=f"Low Stock Alert - {lstk['name']}")

        # D. Congratulations on exceeding sales target alert
        cursor.execute("SELECT SUM(total_amount) FROM sales WHERE status = 'completed' AND date(created_at) = date('now')")
        today_total = cursor.fetchone()[0] or 0.0
        target_limit = float(settings_dict.get('sales_target_alert', 50000))
        
        # Trigger exactly at crossing point
        if today_total >= target_limit and (today_total - total_amount) < target_limit:
            target_msg = f"""🎉 HIGH SALES TARGET SURPASSED!
Today's sales have reached ₹{today_total:,.2f}, successfully crossing the target threshold of ₹{target_limit:,.2f}!
Congratulations to the shift crew!"""
            notifications.push_system_alerts(target_msg, subject="High Sales Target Achieved")

        conn.close()
        
        return jsonify({
            'success': True,
            'invoice_no': invoice_no,
            'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'subtotal': round(subtotal, 2),
            'tax_amount': round(tax_amount, 2),
            'total_amount': round(total_amount, 2),
            'payment_method': payment_method,
            'cash_received': cash_received,
            'cash_change': cash_change,
            'items': items_to_save,
            'shop_settings': settings_dict
        })
        
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({'error': f"Transaction failed: {str(e)}"}), 500

# --------------------------------------------------------------------------
# Inventory Management Routes
# --------------------------------------------------------------------------
@app.route('/inventory', methods=['GET', 'POST'])
def inventory():
    if not is_logged_in():
        return redirect(url_for('login'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    # Process POST actions (Add, Edit, Restock, Adjust)
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'add_product':
            # Admin only for catalog additions
            if not is_admin():
                flash("Unauthorized. Admin privileges required.", "danger")
            else:
                try:
                    barcode = request.form.get('barcode', '').strip() or None
                    name = request.form.get('name', '').strip()
                    brand = request.form.get('brand', '').strip()
                    category = request.form.get('category', '').strip()
                    bottle_size = request.form.get('bottle_size', '').strip()
                    purchase_price = float(request.form.get('purchase_price', 0))
                    selling_price = float(request.form.get('selling_price', 0))
                    gst_percent = float(request.form.get('gst_percent', 18.0))
                    stock = int(request.form.get('stock', 0))
                    low_stock = int(request.form.get('low_stock_threshold', 10))
                    supplier_id = request.form.get('supplier_id')
                    supplier_id = int(supplier_id) if supplier_id else None
                    
                    cursor.execute("""
                        INSERT INTO products (barcode, name, brand, category, bottle_size, purchase_price, selling_price, gst_percent, stock, low_stock_threshold, supplier_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (barcode, name, brand, category, bottle_size, purchase_price, selling_price, gst_percent, stock, low_stock, supplier_id))
                    pid = cursor.lastrowid
                    
                    # Log Initial Stock History
                    if stock > 0:
                        cursor.execute("INSERT INTO stock_history (product_id, quantity, type, notes) VALUES (?, ?, 'purchase', 'Initial inventory addition')", (pid, stock))
                        
                    conn.commit()
                    log_activity(session['user_id'], "add_product", f"Product '{name}' added to inventory catalog.")
                    flash(f"Product '{name}' added successfully!", "success")
                except Exception as e:
                    conn.rollback()
                    flash(f"Error adding product: {str(e)}", "danger")
                    
        elif action == 'edit_product':
            if not is_admin():
                flash("Unauthorized. Admin privileges required.", "danger")
            else:
                try:
                    pid = int(request.form.get('id'))
                    barcode = request.form.get('barcode', '').strip() or None
                    name = request.form.get('name', '').strip()
                    brand = request.form.get('brand', '').strip()
                    category = request.form.get('category', '').strip()
                    bottle_size = request.form.get('bottle_size', '').strip()
                    purchase_price = float(request.form.get('purchase_price', 0))
                    selling_price = float(request.form.get('selling_price', 0))
                    gst_percent = float(request.form.get('gst_percent', 18.0))
                    stock = int(request.form.get('stock', 0))
                    low_stock = int(request.form.get('low_stock_threshold', 10))
                    supplier_id = request.form.get('supplier_id')
                    supplier_id = int(supplier_id) if supplier_id else None
                    
                    # Fetch old stock for audit adjustments
                    cursor.execute("SELECT stock FROM products WHERE id = ?", (pid,))
                    old_prod = cursor.fetchone()
                    old_stock = old_prod['stock'] if old_prod else 0
                    
                    cursor.execute("""
                        UPDATE products 
                        SET barcode = ?, name = ?, brand = ?, category = ?, bottle_size = ?, purchase_price = ?, selling_price = ?, gst_percent = ?, stock = ?, low_stock_threshold = ?, supplier_id = ?
                        WHERE id = ?
                    """, (barcode, name, brand, category, bottle_size, purchase_price, selling_price, gst_percent, stock, low_stock, supplier_id, pid))
                    
                    # Audit trail direct stock adjust log
                    if stock != old_stock:
                        diff = stock - old_stock
                        cursor.execute("""
                            INSERT INTO stock_history (product_id, quantity, type, notes)
                            VALUES (?, ?, 'adjustment', ?)
                        """, (pid, diff, f"Direct stock adjustment from {old_stock} to {stock} by admin"))
                        
                    conn.commit()
                    log_activity(session['user_id'], "edit_product", f"Product '{name}' updated details. Stock: {old_stock} -> {stock}")
                    flash(f"Product '{name}' details updated!", "success")
                except Exception as e:
                    conn.rollback()
                    flash(f"Error updating product: {str(e)}", "danger")
                    
        elif action == 'restock_product':
            # Both admin and cashier can log new stock purchases/inflow
            try:
                pid = int(request.form.get('id'))
                qty = int(request.form.get('quantity', 0))
                notes = request.form.get('notes', '').strip() or "Purchase Restock"
                
                if qty <= 0:
                    flash("Restock quantity must be positive.", "warning")
                else:
                    cursor.execute("SELECT stock, name FROM products WHERE id = ?", (pid,))
                    prod = cursor.fetchone()
                    new_stk = prod['stock'] + qty
                    
                    cursor.execute("UPDATE products SET stock = ? WHERE id = ?", (new_stk, pid))
                    cursor.execute("INSERT INTO stock_history (product_id, quantity, type, notes) VALUES (?, ?, 'purchase', ?)", (pid, qty, notes))
                    
                    conn.commit()
                    log_activity(session['user_id'], "restock", f"Added {qty} units of '{prod['name']}' stock.")
                    flash(f"Restocked {qty} units of '{prod['name']}'!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Error restocking stock: {str(e)}", "danger")
                
        elif action == 'damage_product':
            # Report broken/damaged/spoiled stock
            try:
                pid = int(request.form.get('id'))
                qty = int(request.form.get('quantity', 0))
                notes = request.form.get('notes', '').strip() or "Damaged stock report"
                
                if qty <= 0:
                    flash("Quantity must be positive.", "warning")
                else:
                    cursor.execute("SELECT stock, name FROM products WHERE id = ?", (pid,))
                    prod = cursor.fetchone()
                    if prod['stock'] < qty:
                        flash("Reported damage exceeds current stock levels.", "danger")
                    else:
                        new_stk = prod['stock'] - qty
                        cursor.execute("UPDATE products SET stock = ? WHERE id = ?", (new_stk, pid))
                        cursor.execute("INSERT INTO stock_history (product_id, quantity, type, notes) VALUES (?, ?, 'damaged', ?)", (pid, -qty, notes))
                        
                        conn.commit()
                        log_activity(session['user_id'], "damaged_stock", f"Reported {qty} units of '{prod['name']}' as damaged.")
                        flash(f"Successfully deducted {qty} damaged units of '{prod['name']}'!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Error logging damaged stock: {str(e)}", "danger")
                
        return redirect(url_for('inventory'))
        
    # GET display logic
    cursor.execute("""
        SELECT p.*, s.name as supplier_name 
        FROM products p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        WHERE p.status = 'active'
        ORDER BY p.name ASC
    """)
    products_list = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute("SELECT * FROM suppliers")
    suppliers_list = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    return render_template('inventory.html', products=products_list, suppliers=suppliers_list)

@app.route('/inventory/delete/<int:id>')
def delete_product(id):
    if not is_logged_in() or not is_admin():
        flash("Unauthorized.", "danger")
        return redirect(url_for('inventory'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        # Soft delete to preserve invoice history constraints
        cursor.execute("UPDATE products SET status = 'inactive' WHERE id = ?", (id,))
        conn.commit()
        log_activity(session['user_id'], "delete_product", f"Product ID {id} soft-deleted.")
        flash("Product removed from catalog.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error: {str(e)}", "danger")
        
    conn.close()
    return redirect(url_for('inventory'))

# --------------------------------------------------------------------------
# Sales History, Reprint & Refund View Route
# --------------------------------------------------------------------------
@app.route('/history')
def history():
    if not is_logged_in():
        return redirect(url_for('login'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT s.*, u.full_name as cashier
        FROM sales s
        JOIN users u ON s.user_id = u.id
        ORDER BY s.created_at DESC
    """)
    invoices_list = cursor.fetchall()
    conn.close()
    
    return render_template('history.html', invoices=invoices_list)

@app.route('/api/invoice/<invoice_no>')
def api_invoice_details(invoice_no):
    if not is_logged_in():
        return jsonify({'error': 'Unauthorized'}), 401
        
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT s.*, u.full_name as cashier
        FROM sales s
        JOIN users u ON s.user_id = u.id
        WHERE s.invoice_no = ?
    """, (invoice_no,))
    sale = cursor.fetchone()
    
    if not sale:
        conn.close()
        return jsonify({'error': 'Invoice not found'}), 404
        
    cursor.execute("""
        SELECT si.*, p.name, p.brand, p.bottle_size 
        FROM sale_items si
        JOIN products p ON si.product_id = p.id
        WHERE si.sale_id = ?
    """, (sale['id'],))
    items = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute("SELECT key, value FROM settings")
    settings_dict = {row['key']: row['value'] for row in cursor.fetchall()}
    
    conn.close()
    
    return jsonify({
        'invoice': dict(sale),
        'items': items,
        'shop_settings': settings_dict
    })

@app.route('/history/refund/<int:sale_id>')
def refund_invoice(sale_id):
    if not is_logged_in():
        flash("Unauthorized.", "danger")
        return redirect(url_for('history'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        # Fetch active sale
        cursor.execute("SELECT * FROM sales WHERE id = ? AND status = 'completed'", (sale_id,))
        sale = cursor.fetchone()
        
        if not sale:
            flash("Bill already refunded or not found.", "warning")
        else:
            # 1. Update sale status
            cursor.execute("UPDATE sales SET status = 'refunded' WHERE id = ?", (sale_id,))
            
            # 2. Re-increment product stocks and write stock log
            cursor.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,))
            items = cursor.fetchall()
            
            for item in items:
                cursor.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (item['quantity'], item['product_id']))
                cursor.execute("""
                    INSERT INTO stock_history (product_id, quantity, type, notes)
                    VALUES (?, ?, 'refund', ?)
                """, (item['product_id'], item['quantity'], f"Refunded in Invoice: {sale['invoice_no']}"))
                
            conn.commit()
            log_activity(session['user_id'], "refund", f"Invoice refunded & stock restored: {sale['invoice_no']}")
            
            # C. Push suspicious activity refund alert
            refund_msg = f"""⚠️ SUSPICIOUS ACTIVITY ALERT
A complete refund has been issued for:
Bill No: {sale['invoice_no']}
Refunded Amount: ₹{sale['total_amount']:,.2f}
Cashier Operator: {session.get('username')}
Date: {datetime.now().strftime('%Y-%m-%d %I:%M %p')}"""
            notifications.push_system_alerts(refund_msg, subject=f"Suspicious Activity - Refund {sale['invoice_no']}")
            
            flash(f"Bill {sale['invoice_no']} refunded and stock quantities restored!", "success")
            
    except Exception as e:
        conn.rollback()
        flash(f"Error processing refund: {str(e)}", "danger")
        
    conn.close()
    return redirect(url_for('history'))

# --------------------------------------------------------------------------
# Settings panel
# --------------------------------------------------------------------------
@app.route('/settings', methods=['GET', 'POST'])
def settings():
    if not is_logged_in() or not is_admin():
        flash("Unauthorized. Administrator privileges required.", "danger")
        return redirect(url_for('dashboard'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'save_shop':
            try:
                shop_configs = {
                    'shop_name': request.form.get('shop_name', '').strip(),
                    'shop_address': request.form.get('shop_address', '').strip(),
                    'shop_phone': request.form.get('shop_phone', '').strip(),
                    'shop_gstin': request.form.get('shop_gstin', '').strip(),
                    'receipt_footer': request.form.get('receipt_footer', '').strip()
                }
                for key, val in shop_configs.items():
                    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, val))
                conn.commit()
                log_activity(session['user_id'], "update_settings", "Updated retail shop settings profile.")
                flash("Store configuration details updated successfully!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Error: {str(e)}", "danger")
                
        elif action == 'save_notifications':
            try:
                # Encrypt critical fields safely
                sms_api_key = notifications.encrypt_credential(request.form.get('sms_api_key', '').strip())
                telegram_bot_token = notifications.encrypt_credential(request.form.get('telegram_bot_token', '').strip())
                twilio_auth_token = notifications.encrypt_credential(request.form.get('twilio_auth_token', '').strip())
                smtp_password = notifications.encrypt_credential(request.form.get('smtp_password', '').strip())
                
                configs = {
                    'notify_sms_enabled': request.form.get('notify_sms_enabled', 'false'),
                    'notify_whatsapp_enabled': request.form.get('notify_whatsapp_enabled', 'false'),
                    'notify_telegram_enabled': request.form.get('notify_telegram_enabled', 'false'),
                    'notify_email_enabled': request.form.get('notify_email_enabled', 'false'),
                    'telegram_chat_id': request.form.get('telegram_chat_id', '').strip(),
                    'twilio_sid': request.form.get('twilio_sid', '').strip(),
                    'twilio_phone': request.form.get('twilio_phone', '').strip(),
                    'notify_sms_recipients': request.form.get('notify_sms_recipients', '').strip(),
                    'notify_whatsapp_recipients': request.form.get('notify_whatsapp_recipients', '').strip(),
                    'sms_provider': request.form.get('sms_provider', 'fast2sms'),
                    'smtp_server': request.form.get('smtp_server', '').strip(),
                    'smtp_port': request.form.get('smtp_port', '587').strip(),
                    'smtp_user': request.form.get('smtp_user', '').strip(),
                    'admin_email': request.form.get('admin_email', '').strip(),
                    'report_time': request.form.get('report_time', '22:00').strip(),
                    'sales_target_alert': request.form.get('sales_target_alert', '50000').strip(),
                    'receipt_recipient_mobile': request.form.get('receipt_recipient_mobile', '').strip(),
                    'receipt_send_sms_enabled': 'true' if request.form.get('receipt_send_sms_enabled') else 'false',
                    'receipt_send_whatsapp_enabled': 'true' if request.form.get('receipt_send_whatsapp_enabled') else 'false'
                }
                
                # Write to database
                for key, val in configs.items():
                    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, val))
                    
                # Save secure values if provided
                if request.form.get('sms_api_key'):
                    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('sms_api_key', ?)", (sms_api_key,))
                if request.form.get('telegram_bot_token'):
                    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('telegram_bot_token', ?)", (telegram_bot_token,))
                if request.form.get('twilio_auth_token'):
                    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('twilio_auth_token', ?)", (twilio_auth_token,))
                if request.form.get('smtp_password'):
                    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('smtp_password', ?)", (smtp_password,))
                
                conn.commit()
                log_activity(session['user_id'], "save_notifications", "Updated alerts and notification configurations profile.")
                flash("Notification and Alerts configurations updated successfully!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Failed to update alert settings: {str(e)}", "danger")

        elif action == 'create_backup':
            success, msg = backup.perform_backup()
            if success:
                log_activity(session['user_id'], "manual_backup", f"Created manual backup snapshot: {msg}")
                notifications.push_system_alerts(f"🔄 Manual Database snapshot backup compiled successfully.\nFile: {msg}", subject="System Backup Completed")
                flash(f"Snapshot created successfully: {msg}", "success")
            else:
                flash(f"Backup failed: {msg}", "danger")
                
        elif action == 'restore_backup':
            filename = request.form.get('filename')
            success, msg = backup.restore_backup(filename)
            if success:
                log_activity(session['user_id'], "restore_backup", f"Restored system snapshot: {filename}")
                flash("Database restored successfully!", "success")
            else:
                flash(f"Restore failed: {msg}", "danger")
                
        elif action == 'add_user':
            try:
                username = request.form.get('username', '').strip()
                fullname = request.form.get('fullname', '').strip()
                pwd = request.form.get('password')
                role = request.form.get('role', 'cashier')
                
                hashed_pwd = generate_password_hash(pwd)
                cursor.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
                               (username, hashed_pwd, role, fullname))
                conn.commit()
                log_activity(session['user_id'], "create_user", f"Created operator user account: {username}")
                flash(f"User account '{username}' registered successfully!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Failed to register account: {str(e)}", "danger")
                
        elif action == 'add_supplier':
            try:
                name = request.form.get('name', '').strip()
                phone = request.form.get('phone', '').strip() or None
                email = request.form.get('email', '').strip() or None
                address = request.form.get('address', '').strip() or None
                
                cursor.execute("INSERT INTO suppliers (name, phone, email, address) VALUES (?, ?, ?, ?)",
                               (name, phone, email, address))
                conn.commit()
                log_activity(session['user_id'], "create_supplier", f"Registered supplier: {name}")
                flash(f"Supplier '{name}' registered successfully!", "success")
            except Exception as e:
                conn.rollback()
                flash(f"Failed to register supplier: {str(e)}", "danger")
                
        return redirect(url_for('settings'))
        
    # GET settings configuration
    cursor.execute("SELECT key, value FROM settings")
    settings_dict = {row['key']: row['value'] for row in cursor.fetchall()}
    
    cursor.execute("SELECT id, username, role, full_name, status FROM users")
    users_list = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute("SELECT * FROM suppliers ORDER BY name ASC")
    suppliers_list = [dict(row) for row in cursor.fetchall()]
    
    backup_files = backup.list_backups()
    
    # Fetch Audit logs
    cursor.execute("""
        SELECT al.*, u.username 
        FROM activity_logs al
        LEFT JOIN users u ON al.user_id = u.id
        ORDER BY al.created_at DESC
        LIMIT 20
    """)
    system_logs = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    return render_template('settings.html',
                           settings=settings_dict,
                           users=users_list,
                           suppliers=suppliers_list,
                           backups=backup_files,
                           logs=system_logs)

# --------------------------------------------------------------------------
# Operator User CRUD management
# --------------------------------------------------------------------------
@app.route('/settings/delete_supplier/<int:id>')
def delete_supplier(id):
    if not is_logged_in() or not is_admin():
        flash("Unauthorized.", "danger")
        return redirect(url_for('settings'))
        
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT name FROM suppliers WHERE id = ?", (id,))
        s = cursor.fetchone()
        if s:
            name = s['name']
            # Dissociate products supplier references first to maintain foreign key integrity
            cursor.execute("UPDATE products SET supplier_id = NULL WHERE supplier_id = ?", (id,))
            cursor.execute("DELETE FROM suppliers WHERE id = ?", (id,))
            conn.commit()
            log_activity(session['user_id'], "delete_supplier", f"Removed supplier: {name}")
            flash(f"Supplier '{name}' removed successfully.", "success")
        else:
            flash("Supplier not found.", "warning")
    except Exception as e:
        conn.rollback()
        flash(f"Error: {str(e)}", "danger")
    conn.close()
    return redirect(url_for('settings'))

# --------------------------------------------------------------------------
# Operator User CRUD management
# --------------------------------------------------------------------------
@app.route('/settings/delete_user/<int:id>')
def delete_user(id):
    if not is_logged_in() or not is_admin():
        flash("Unauthorized.", "danger")
        return redirect(url_for('settings'))
        
    if id == session['user_id']:
        flash("Cannot delete your own active administrator account.", "warning")
        return redirect(url_for('settings'))
        
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT username FROM users WHERE id = ?", (id,))
        u = cursor.fetchone()
        if u:
            username = u['username']
            cursor.execute("DELETE FROM users WHERE id = ?", (id,))
            conn.commit()
            log_activity(session['user_id'], "delete_user", f"Removed operator user account: {username}")
            flash(f"Operator user account '{username}' removed successfully.", "success")
        else:
            flash("User account not found.", "warning")
    except Exception as e:
        conn.rollback()
        flash(f"Error: {str(e)}", "danger")
    conn.close()
    return redirect(url_for('settings'))

@app.route('/settings/edit_user/<int:id>', methods=['POST'])
def edit_user(id):
    if not is_logged_in() or not is_admin():
        flash("Unauthorized.", "danger")
        return redirect(url_for('settings'))
        
    conn = get_db()
    cursor = conn.cursor()
    try:
        username = request.form.get('username', '').strip()
        fullname = request.form.get('fullname', '').strip()
        pwd = request.form.get('password')
        role = request.form.get('role', 'cashier')
        
        # Check if username is already taken by another user
        cursor.execute("SELECT id FROM users WHERE username = ? AND id != ?", (username, id))
        exists = cursor.fetchone()
        if exists:
            flash(f"Username '{username}' is already taken.", "danger")
        else:
            if pwd:
                hashed_pwd = generate_password_hash(pwd)
                cursor.execute("""
                    UPDATE users 
                    SET username = ?, full_name = ?, password_hash = ?, role = ?
                    WHERE id = ?
                """, (username, fullname, hashed_pwd, role, id))
            else:
                cursor.execute("""
                    UPDATE users 
                    SET username = ?, full_name = ?, role = ?
                    WHERE id = ?
                """, (username, fullname, role, id))
            conn.commit()
            log_activity(session['user_id'], "edit_user", f"Updated operator account: {username}")
            flash(f"Operator '{username}' details updated successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error updating operator: {str(e)}", "danger")
    conn.close()
    return redirect(url_for('settings'))

# --------------------------------------------------------------------------
# API Connections Testers
# --------------------------------------------------------------------------
@app.route('/api/notifications/test/<channel>', methods=['POST'])
def api_test_notification(channel):
    if not is_logged_in() or not is_admin():
        return jsonify({'error': 'Unauthorized'}), 401
        
    # Read settings directly
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT key, value FROM settings")
    settings = {row['key']: row['value'] for row in cursor.fetchall()}
    conn.close()
    
    message = f"🔔 Test Alert from LiquorDesk POS\nConnection verified successfully on {datetime.now().strftime('%Y-%m-%d %I:%M %p')}.\nSystem status: ONLINE-HYBRID ACTIVE."
    
    try:
        if channel == 'telegram':
            token = notifications.decrypt_credential(settings.get('telegram_bot_token', ''))
            chat_id = settings.get('telegram_chat_id', '')
            if not token or not chat_id:
                return jsonify({'error': 'Telegram bot credentials incomplete. Please configure and save first.'}), 400
            notifications.post_telegram_message(token, chat_id, message)
            
        elif channel == 'whatsapp':
            sid = settings.get('twilio_sid', '')
            token = notifications.decrypt_credential(settings.get('twilio_auth_token', ''))
            sender = settings.get('twilio_phone', '')
            # Recipient is the first number in the list
            recipients = settings.get('notify_whatsapp_recipients', '').split(',')
            recipient = recipients[0].strip() if recipients else ""
            if not sid or not token or not sender or not recipient:
                return jsonify({'error': 'Twilio credentials or WhatsApp recipient number incomplete.'}), 400
            notifications.post_twilio_whatsapp(sid, token, sender, recipient, message)
            
        elif channel == 'sms':
            api_key = notifications.decrypt_credential(settings.get('sms_api_key', ''))
            provider = settings.get('sms_provider', 'fast2sms')
            recipients = settings.get('notify_sms_recipients', '').split(',')
            recipient = recipients[0].strip() if recipients else ""
            if not api_key or not recipient:
                return jsonify({'error': 'SMS Gateway credentials or recipient numbers missing.'}), 400
            if provider == 'fast2sms':
                notifications.post_fast2sms(api_key, recipient, message)
            elif provider == 'textlocal':
                notifications.post_textlocal(api_key, recipient, message)
            elif provider == 'msg91':
                notifications.post_msg91(api_key, recipient, message)
                
        elif channel == 'email':
            server = settings.get('smtp_server', '')
            port = settings.get('smtp_port', '587')
            user = settings.get('smtp_user', '')
            pwd = notifications.decrypt_credential(settings.get('smtp_password', ''))
            recipient = settings.get('admin_email', '')
            if not server or not user or not pwd or not recipient:
                return jsonify({'error': 'Email SMTP host details or recipient address incomplete.'}), 400
            notifications.post_smtp_email(server, port, user, pwd, recipient, "LiquorDesk POS Connection Test", message)
            
        else:
            return jsonify({'error': 'Unsupported channel type'}), 400
            
        return jsonify({'success': True, 'msg': f'Test message successfully sent to {channel.capitalize()}!'})
        
    except Exception as e:
        return jsonify({'error': f'Connection test failed: {str(e)}'}), 500

# --------------------------------------------------------------------------
# Advanced AI Stock Trend Prediction
# --------------------------------------------------------------------------
@app.route('/api/prediction')
def api_prediction():
    """Uses a pure Python-based simple linear regression algorithm to predict sales demand over the next 7 days."""
    if not is_logged_in():
        return jsonify({'error': 'Unauthorized'}), 401
        
    conn = get_db()
    cursor = conn.cursor()
    
    # 1. Fetch sales transactions grouped by day over the last 30 days
    # Format: day (relative offset 0-29), count
    cursor.execute("""
        SELECT date(created_at) as sale_date, SUM(total_amount) as total_revenue
        FROM sales
        WHERE status = 'completed' AND date(created_at) >= date('now', '-30 days')
        GROUP BY sale_date
        ORDER BY sale_date ASC
    """)
    sales_trend = cursor.fetchall()
    
    # If insufficient history to fit a slope (we need at least 3 distinct days)
    if len(sales_trend) < 3:
        conn.close()
        return jsonify({
            'status': 'insufficient_data',
            'msg': 'Add more billing transaction logs to initialize forecasting model.'
        })
        
    # Build X (relative days 0, 1, 2...) and Y (revenues)
    start_date = datetime.strptime(sales_trend[0]['sale_date'], '%Y-%m-%d')
    x_val = []
    y_val = []
    for row in sales_trend:
        curr_date = datetime.strptime(row['sale_date'], '%Y-%m-%d')
        days_offset = (curr_date - start_date).days
        x_val.append(days_offset)
        y_val.append(row['total_revenue'])
        
    # Linear Regression Formulas:
    # slope (m) = [N*sum(xy) - sum(x)*sum(y)] / [N*sum(x^2) - (sum(x))^2]
    # intercept (c) = [sum(y) - m*sum(x)] / N
    n = len(x_val)
    sum_x = sum(x_val)
    sum_y = sum(y_val)
    sum_xy = sum(x * y for x, y in zip(x_val, y_val))
    sum_x_sq = sum(x ** 2 for x in x_val)
    
    denom = (n * sum_x_sq) - (sum_x ** 2)
    if denom == 0:
        slope = 0.0
    else:
        slope = ((n * sum_xy) - (sum_x * sum_y)) / denom
        
    intercept = (sum_y - (slope * sum_x)) / n
    
    # Predict next 7 days (offsets from today)
    today = datetime.now()
    today_offset = (today - start_date).days
    
    predictions = []
    total_forecasted = 0.0
    for i in range(1, 8):
        future_day = today + timedelta(days=i)
        pred_offset = today_offset + i
        pred_val = (slope * pred_offset) + intercept
        # Clamp to 0 in case slope is steeply negative
        pred_val = max(0.0, round(pred_val, 2))
        total_forecasted += pred_val
        predictions.append({
            'date': future_day.strftime('%Y-%m-%d'),
            'amount': pred_val
        })
        
    # Predict low-stock replenishment guidelines
    cursor.execute("""
        SELECT name, bottle_size, stock, low_stock_threshold,
               (SELECT SUM(quantity) FROM sale_items si JOIN sales s ON si.sale_id = s.id WHERE si.product_id = p.id AND s.status='completed' AND s.created_at >= date('now', '-30 days')) as monthly_velocity
        FROM products p
        WHERE p.status = 'active' AND p.stock <= p.low_stock_threshold
    """)
    replenish_list = []
    for row in cursor.fetchall():
        vel = row['monthly_velocity'] if row['monthly_velocity'] else 0
        # Weekly requirement estimate
        weekly_req = int(vel / 4)
        suggested_restock = max(weekly_req * 2, 10)  # Min restock safety check
        replenish_list.append({
            'name': row['name'],
            'size': row['bottle_size'],
            'stock': row['stock'],
            'suggested': suggested_restock
        })
        
    conn.close()
    
    return jsonify({
        'status': 'success',
        'slope': round(slope, 2),
        'trend': 'upward' if slope > 0 else 'downward' if slope < 0 else 'flat',
        'forecast': predictions,
        'total_forecasted': round(total_forecasted, 2),
        'replenish_suggestions': replenish_list
    })

# --------------------------------------------------------------------------
# Reports View Route and Exporters
# --------------------------------------------------------------------------
@app.route('/reports')
def reports():
    if not is_logged_in():
        return redirect(url_for('login'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    # Basic category grouping metrics
    cursor.execute("""
        SELECT p.category, SUM(si.quantity) as sold_qty, SUM(si.total_amount) as revenue
        FROM sale_items si
        JOIN products p ON si.product_id = p.id
        JOIN sales s ON si.sale_id = s.id
        WHERE s.status = 'completed'
        GROUP BY p.category
        ORDER BY revenue DESC
    """)
    category_reports = cursor.fetchall()

    # Brand performance grouping
    cursor.execute("""
        SELECT p.brand, SUM(si.quantity) as sold_qty, SUM(si.total_amount) as revenue
        FROM sale_items si
        JOIN products p ON si.product_id = p.id
        JOIN sales s ON si.sale_id = s.id
        WHERE s.status = 'completed'
        GROUP BY p.brand
        ORDER BY revenue DESC
    """)
    brand_reports = cursor.fetchall()
    
    # Calculate total revenue, tax, and purchase costs for profit/GST summary
    cursor.execute("""
        SELECT SUM(s.total_amount) as total_rev, SUM(s.tax_amount) as total_tax,
               SUM(si.quantity * p.purchase_price) as total_cost
        FROM sale_items si
        JOIN sales s ON si.sale_id = s.id
        JOIN products p ON si.product_id = p.id
        WHERE s.status = 'completed'
    """)
    finance_stats = cursor.fetchone()
    total_revenue = finance_stats['total_rev'] if finance_stats['total_rev'] else 0.0
    total_tax = finance_stats['total_tax'] if finance_stats['total_tax'] else 0.0
    total_cost = finance_stats['total_cost'] if finance_stats['total_cost'] else 0.0
    net_profit = total_revenue - total_tax - total_cost

    # Cashier breakdown
    cursor.execute("""
        SELECT u.full_name as cashier_name, COUNT(s.id) as bills, SUM(s.total_amount) as sales
        FROM sales s
        JOIN users u ON s.user_id = u.id
        WHERE s.status = 'completed'
        GROUP BY s.user_id
    """)
    cashier_reports = cursor.fetchall()

    conn.close()
    
    return render_template('reports.html',
                           category_reports=category_reports,
                           brand_reports=brand_reports,
                           total_revenue=total_revenue,
                           total_tax=total_tax,
                           net_profit=net_profit,
                           cashier_reports=cashier_reports)

@app.route('/reports/export/<format_type>')
def export_sales(format_type):
    """Exports sales reports in a 100% offline-compatible Excel XML/CSV layout."""
    if not is_logged_in():
        return "Unauthorized", 401
        
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT s.invoice_no, u.username as cashier, s.customer_phone, s.subtotal, s.tax_amount, s.total_amount, s.payment_method, s.created_at, s.status
        FROM sales s
        JOIN users u ON s.user_id = u.id
        ORDER BY s.created_at DESC
    """)
    sales_rows = cursor.fetchall()
    conn.close()
    
    # Excel-friendly CSV export (completely self-contained, no excel library needed)
    csv_data = "Invoice No,Cashier,Customer Phone,Subtotal,Tax (GST),Total,Payment Method,Date,Status\n"
    for row in sales_rows:
        phone = row['customer_phone'] if row['customer_phone'] else 'N/A'
        csv_data += f"{row['invoice_no']},{row['cashier']},{phone},{row['subtotal']},{row['tax_amount']},{row['total_amount']},{row['payment_method']},{row['created_at']},{row['status']}\n"
        
    # Write to local file
    os.makedirs(config.BACKUP_DIR, exist_ok=True)
    report_filename = f"sales_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    report_filepath = os.path.join(config.BACKUP_DIR, report_filename)
    
    with open(report_filepath, 'w', encoding='utf-8') as f:
        f.write(csv_data)
        
    return send_file(report_filepath, mimetype='text/csv', as_attachment=True, download_name=report_filename)

@app.route('/reports/reset', methods=['POST'])
def reset_reports():
    if not is_logged_in() or not is_admin():
        flash("Unauthorized. Admin privileges required.", "danger")
        return redirect(url_for('reports'))
        
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM sale_items")
        cursor.execute("DELETE FROM sales")
        cursor.execute("DELETE FROM stock_history WHERE type IN ('sale', 'refund')")
        conn.commit()
        log_activity(session['user_id'], "reset_reports", "Cleared all sales transaction ledger data.")
        flash("All sales reports and transaction history have been reset successfully!", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error resetting reports: {str(e)}", "danger")
    finally:
        conn.close()
        
    return redirect(url_for('reports'))

if __name__ == '__main__':
    # Start notification background daemon (only in the child execution block in Flask debugger)
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not app.debug:
        notifications.start_notification_daemon()
        
    # Launch on Port 5000 (Low-end responsive local server)
    app.run(host='127.0.0.1', port=5000, debug=True)
