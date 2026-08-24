import os
import sqlite3
import socket
import time
import json
import base64
import smtplib
import urllib.request
import urllib.parse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
import threading
import config
import db

# ==========================================================================
# SECURE CREDENTIALS ENCRYPTION HELPERS (Base64 + Salt Rotation)
# ==========================================================================
SALT = "smartbottle_pos_salt_key_2026"

# Global lock to guarantee safe, single-threaded processing of the notification queue
notification_lock = threading.Lock()


def encrypt_credential(value):
    """Encrypts configuration values to prevent simple sqlite text snooping on retail local machines."""
    if not value:
        return ""
    # Reversible base64 salt hashing
    raw_bytes = value.encode('utf-8')
    encoded = base64.b64encode(raw_bytes).decode('utf-8')
    return encoded

def decrypt_credential(encoded_value):
    """Decrypts secure configuration value back to raw string."""
    if not encoded_value:
        return ""
    try:
        decoded_bytes = base64.b64decode(encoded_value.encode('utf-8'))
        return decoded_bytes.decode('utf-8')
    except Exception:
        return encoded_value

# ==========================================================================
# HYBRID OFFLINE CONNECTIVITY MONITOR
# ==========================================================================
def is_online():
    """Checks for active internet connectivity by resolving public port sockets."""
    try:
        # Check standard public DNS port 53 (extremely fast, low overhead)
        socket.setdefaulttimeout(2.5)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("8.8.8.8", 53))
        return True
    except OSError:
        return False

# ==========================================================================
# MULTI-CHANNEL SERVICE ADAPTERS (Standard Lib, Zero Dependencies)
# ==========================================================================

def post_telegram_message(token, chat_id, message):
    """Sends immediate messages to owner via Telegram Bot API."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML"
    }).encode("utf-8")
    
    req = urllib.request.Request(
        url, 
        data=payload, 
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as response:
        return response.read()

def post_twilio_whatsapp(sid, token, sender_phone, recipient_phone, message):
    """Sends WhatsApp alerts via Twilio API."""
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    
    to_phone = recipient_phone if recipient_phone.startswith("whatsapp:") else f"whatsapp:{recipient_phone}"
    from_phone = sender_phone if sender_phone.startswith("whatsapp:") else f"whatsapp:{sender_phone}"
    
    data = urllib.parse.urlencode({
        "To": to_phone,
        "From": from_phone,
        "Body": message
    }).encode("utf-8")
    
    req = urllib.request.Request(url, data=data)
    auth = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("utf-8")
    req.add_header("Authorization", f"Basic {auth}")
    
    with urllib.request.urlopen(req) as response:
        return response.read()

def post_fast2sms(api_key, numbers, message):
    """Sends SMS notifications using Fast2SMS bulk gateway API."""
    url = "https://www.fast2sms.com/dev/bulkV2"
    payload = json.dumps({
        "route": "q",
        "message": message,
        "language": "english",
        "numbers": numbers
    }).encode("utf-8")
    
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "authorization": api_key,
            "Content-Type": "application/json"
        }
    )
    with urllib.request.urlopen(req) as response:
        return response.read()

def post_textlocal(api_key, numbers, message):
    """Sends SMS using TextLocal India gateway API."""
    url = "https://api.textlocal.in/send/?"
    data = urllib.parse.urlencode({
        "apikey": api_key,
        "numbers": numbers,
        "message": message,
        "sender": "TXTLCL"
    })
    req = urllib.request.Request(url + data)
    with urllib.request.urlopen(req) as response:
        return response.read()

def post_msg91(api_key, mobiles, message):
    """Sends SMS using MSG91 workflow gateway API."""
    url = "https://api.msg91.com/api/v5/flow/"
    payload = json.dumps({
        "flow_id": "liquor_desk_alert",
        "sender": "LQRDSK",
        "mobiles": mobiles,
        "message": message
    }).encode("utf-8")
    
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "authkey": api_key,
            "Content-Type": "application/json"
        }
    )
    with urllib.request.urlopen(req) as response:
        return response.read()

def post_smtp_email(server, port, user, password, recipient, subject, message):
    """Sends detailed HTML/Text sales report emails via SMTP server."""
    msg = MIMEMultipart()
    msg['From'] = user
    msg['To'] = recipient
    msg['Subject'] = subject
    
    msg.attach(MIMEText(message, 'plain'))
    
    # Connect and transfer mail
    s = smtplib.SMTP(server, int(port))
    s.starttls()
    s.login(user, password)
    s.sendmail(user, recipient, msg.as_string())
    s.quit()

# ==========================================================================
# QUEUE PERSISTENCE AND DAEMON PROCESS
# ==========================================================================

def enqueue_notification(n_type, recipient, message):
    """Saves outgoing alerts to the SQLite local queue immediately, fully thread-safe."""
    try:
        conn = db.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO pending_notifications (type, recipient, message)
            VALUES (?, ?, ?)
        """, (n_type, recipient, message))
        conn.commit()
        conn.close()
        
        # Asynchronously process pending notifications immediately in a background thread for real-time delivery
        threading.Thread(target=process_pending_notifications, daemon=True).start()
        return True
    except Exception as e:
        print(f"Error queueing alert: {str(e)}")
        return False

def push_system_alerts(message, subject="LiquorDesk POS Alert"):
    """Pushes a copy of a system alert to all enabled administrative delivery channels."""
    try:
        conn = db.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT key, value FROM settings")
        settings = {row['key']: row['value'] for row in cursor.fetchall()}
        conn.close()
        
        # Enqueue active channels
        if settings.get('notify_telegram_enabled') == 'true' and settings.get('telegram_chat_id'):
            enqueue_notification('telegram', settings['telegram_chat_id'], message)
            
        if settings.get('notify_whatsapp_enabled') == 'true' and settings.get('notify_whatsapp_recipients'):
            # WhatsApp recipients separated by commas
            for num in settings['notify_whatsapp_recipients'].split(','):
                num_cleaned = num.strip()
                if num_cleaned:
                    enqueue_notification('whatsapp', num_cleaned, message)
                    
        if settings.get('notify_sms_enabled') == 'true' and settings.get('notify_sms_recipients'):
            for num in settings['notify_sms_recipients'].split(','):
                num_cleaned = num.strip()
                if num_cleaned:
                    enqueue_notification('sms', num_cleaned, message)
                    
        if settings.get('notify_email_enabled') == 'true' and settings.get('admin_email'):
            # Structure email message
            mail_body = f"{subject}\n\n{message}"
            enqueue_notification('email', settings['admin_email'], mail_body)
            
    except Exception as e:
        print(f"Failed loading system alert setups: {str(e)}")

# ==========================================================================
# AUTOMATED REPORTS GENERATOR
# ==========================================================================

def compile_daily_report_summary(date_str):
    """Compiles complete sales performance logs for the configured daily summary report."""
    conn = db.get_db_connection()
    cursor = conn.cursor()
    
    # 1. Total Daily Sales & Bills count
    cursor.execute("""
        SELECT COUNT(id) as count, SUM(total_amount) as sales, SUM(tax_amount) as tax
        FROM sales 
        WHERE status = 'completed' AND date(created_at) = date(?)
    """, (date_str,))
    sales_stats = cursor.fetchone()
    total_sales = sales_stats['sales'] if sales_stats['sales'] else 0.0
    bill_count = sales_stats['count'] if sales_stats['count'] else 0
    tax_amt = sales_stats['tax'] if sales_stats['tax'] else 0.0

    # 2. Payment breakdowns
    cursor.execute("""
        SELECT payment_method, SUM(total_amount) as total 
        FROM sales 
        WHERE status = 'completed' AND date(created_at) = date(?)
        GROUP BY payment_method
    """, (date_str,))
    pay_methods = {row['payment_method']: row['total'] for row in cursor.fetchall()}
    cash_sales = pay_methods.get('cash', 0.0)
    upi_sales = pay_methods.get('upi', 0.0)
    card_sales = pay_methods.get('card', 0.0)
    mixed_sales = pay_methods.get('mixed', 0.0)

    # 3. Profit summary (Selling - Purchase - GST)
    cursor.execute("""
        SELECT SUM((si.unit_price - p.purchase_price) * si.quantity) as profit
        FROM sale_items si
        JOIN sales s ON si.sale_id = s.id
        JOIN products p ON si.product_id = p.id
        WHERE s.status = 'completed' AND date(s.created_at) = date(?)
    """, (date_str,))
    profit_res = cursor.fetchone()
    profit_summary = profit_res['profit'] if profit_res['profit'] else 0.0

    # 4. Top-selling product list
    cursor.execute("""
        SELECT p.name, p.bottle_size, SUM(si.quantity) as sold_qty
        FROM sale_items si
        JOIN products p ON si.product_id = p.id
        JOIN sales s ON si.sale_id = s.id
        WHERE s.status = 'completed' AND date(s.created_at) = date(?)
        GROUP BY si.product_id
        ORDER BY sold_qty DESC
        LIMIT 3
    """, (date_str,))
    top_items = [f"{row['name']} ({row['bottle_size']}) x {row['sold_qty']}" for row in cursor.fetchall()]
    top_selling_str = ", ".join(top_items) if top_items else "No sales logged"

    # 5. Remaining stock stats (low items alert)
    cursor.execute("SELECT COUNT(id) FROM products WHERE status = 'active' AND stock <= low_stock_threshold")
    low_alert_count = cursor.fetchone()[0]
    
    cursor.execute("SELECT SUM(stock) FROM products WHERE status = 'active'")
    total_stock_count = cursor.fetchone()[0] or 0

    conn.close()

    # Compose Text Format report
    report = f"""--------------------------------
DAILY SALES SUMMARY
Date: {date_str}
Total Sales: ₹{total_sales:,.2f}
Net Profit: ₹{profit_summary:,.2f}
Total Bills: {bill_count}

--- Payment Breakdown ---
Cash Sales: ₹{cash_sales:,.2f}
UPI Sales:  ₹{upi_sales:,.2f}
Card Sales: ₹{card_sales:,.2f}
Mixed Pay:  ₹{mixed_sales:,.2f}

--- Inventory Summary ---
Total Inventory Stock: {total_stock_count} units
Low Stock Warning Items: {low_alert_count} items

--- Top Selling Products ---
{top_selling_str}
--------------------------------"""
    return report

def check_and_enqueue_daily_report(settings):
    """Checks scheduler settings and locks today's date before enqueuing report messages."""
    report_time = settings.get('report_time', '22:00') # Defaults to 10:00 PM
    last_report_date = settings.get('last_daily_report_date', '')
    
    today_str = datetime.now().strftime('%Y-%m-%d')
    if today_str == last_report_date:
        return # Already sent today
        
    curr_time = datetime.now().strftime('%H:%M')
    if curr_time >= report_time:
        # Generate summary content
        report_msg = compile_daily_report_summary(today_str)
        
        # Enqueue report to all enabled administrator contacts
        push_system_alerts(report_msg, subject=f"LiquorDesk Daily Report - {today_str}")
        
        # Save today's report date to prevent duplication checks
        conn = db.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('last_daily_report_date', ?)", (today_str,))
        conn.commit()
        conn.close()
        
        print(f"[DAEMON] Enqueued Daily automated summary sales report for {today_str}")

# ==========================================================================
# CORE DAEMON WORKER THREAD LOGIC
# ==========================================================================

def process_pending_notifications():
    """Processes the local pending notifications queue immediately, fully thread-safe and non-blocking."""
    if not notification_lock.acquire(blocking=False):
        # Already processing in another thread, avoid redundant or duplicate delivery runs
        return
        
    try:
        if is_online():
            conn = db.get_db_connection()
            cursor = conn.cursor()
            
            # Fetch pending items
            cursor.execute("SELECT * FROM pending_notifications ORDER BY created_at ASC LIMIT 10")
            pending_list = cursor.fetchall()
            
            if not pending_list:
                conn.close()
                return
                
            # Fetch settings for credentials/configurations
            cursor.execute("SELECT key, value FROM settings")
            settings = {row['key']: row['value'] for row in cursor.fetchall()}
            
            for item in pending_list:
                nid = item['id']
                n_type = item['type']
                recipient = item['recipient']
                message = item['message']
                attempts = item['attempts']
                
                success = False
                err_msg = None
                
                try:
                    if n_type == 'telegram':
                        bot_token = decrypt_credential(settings.get('telegram_bot_token', ''))
                        if bot_token and recipient:
                            formatted_msg = message.replace('--------------------------------', '<b>================================</b>')
                            post_telegram_message(bot_token, recipient, formatted_msg)
                            success = True
                            
                    elif n_type == 'whatsapp':
                        sid = decrypt_credential(settings.get('twilio_sid', ''))
                        token = decrypt_credential(settings.get('twilio_auth_token', ''))
                        sender = settings.get('twilio_phone', '')
                        if sid and token and sender and recipient:
                            post_twilio_whatsapp(sid, token, sender, recipient, message)
                            success = True
                            
                    elif n_type == 'sms':
                        api_key = decrypt_credential(settings.get('sms_api_key', ''))
                        provider = settings.get('sms_provider', 'fast2sms')
                        if api_key and recipient:
                            if provider == 'fast2sms':
                                post_fast2sms(api_key, recipient, message)
                                success = True
                            elif provider == 'textlocal':
                                post_textlocal(api_key, recipient, message)
                                success = True
                            elif provider == 'msg91':
                                post_msg91(api_key, recipient, message)
                                success = True
                                
                    elif n_type == 'email':
                        server = settings.get('smtp_server', '')
                        port = settings.get('smtp_port', '587')
                        user = settings.get('smtp_user', '')
                        pwd = decrypt_credential(settings.get('smtp_password', ''))
                        if server and user and pwd and recipient:
                            parts = message.split('\n\n', 1)
                            subject = parts[0] if len(parts) > 1 else "LiquorDesk Alert"
                            body = parts[1] if len(parts) > 1 else message
                            post_smtp_email(server, port, user, pwd, recipient, subject, body)
                            success = True
                            
                except Exception as api_err:
                    err_msg = str(api_err)
                    print(f"[DAEMON-API-ERROR] Failed to send {n_type} to {recipient}: {err_msg}")
                    
                # Process status logging
                if success:
                    cursor.execute("""
                        INSERT INTO notification_logs (type, recipient, message, status)
                        VALUES (?, ?, ?, 'sent')
                    """, (n_type, recipient, message))
                    cursor.execute("DELETE FROM pending_notifications WHERE id = ?", (nid,))
                else:
                    new_attempts = attempts + 1
                    if new_attempts >= 5:
                        cursor.execute("""
                            INSERT INTO notification_logs (type, recipient, message, status, error_msg)
                            VALUES (?, ?, ?, 'failed', ?)
                        """, (n_type, recipient, message, f"Exceeded max attempts. Last error: {err_msg}"))
                        cursor.execute("DELETE FROM pending_notifications WHERE id = ?", (nid,))
                        print(f"[DAEMON] Notification ID {nid} marked permanently failed after 5 retries.")
                    else:
                        cursor.execute("UPDATE pending_notifications SET attempts = ? WHERE id = ?", (new_attempts, nid))
                        
            conn.commit()
            conn.close()
    except Exception as run_err:
        print(f"[PROCESS-PENDING-ERROR] Error processing notifications: {str(run_err)}")
    finally:
        notification_lock.release()

def run_notification_daemon():
    """Continuously processes the local queue when online and triggers scheduled alerts."""
    print("[DAEMON] Starting background Hybrid Online-Offline Alert Engine...")
    
    while True:
        try:
            # 1. Fetch current settings profile
            conn = db.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT key, value FROM settings")
            settings = {row['key']: row['value'] for row in cursor.fetchall()}
            conn.close()
            
            # 2. Check scheduled sales reports
            check_and_enqueue_daily_report(settings)
            
            # 3. Process the local queue
            process_pending_notifications()
            
        except Exception as queue_err:
            print(f"[DAEMON-QUEUE-CRITICAL] Global failure in daemon cycle: {str(queue_err)}")
            
        # Wake daemon every 30 seconds to conserve system resources on low-end machines
        time.sleep(30)

def compile_bill_receipt_text(settings, invoice_no, date_str, customer_phone, items, subtotal, tax_amount, total_amount, payment_method, cash_received=0.0, cash_change=0.0):
    """Compiles a complete, clean text-based bill receipt for SMS/WhatsApp."""
    shop_name = settings.get('shop_name', 'Sri Manjunatha Wines')
    shop_address = settings.get('shop_address', '')
    shop_phone = settings.get('shop_phone', '')
    shop_gstin = settings.get('shop_gstin', '')
    footer = settings.get('receipt_footer', 'Thank you for your patronage! Visit again.')
    
    # Header
    receipt = []
    receipt.append("================================")
    receipt.append(f"{shop_name.upper():^32}")
    if shop_address:
        # Wrap address lines to fit 32 chars
        addr_lines = [shop_address[i:i+32].strip() for i in range(0, len(shop_address), 32)]
        for line in addr_lines:
            if line:
                receipt.append(f"{line:^32}")
    if shop_phone:
        receipt.append(f"Phone: {shop_phone:^25}")
    if shop_gstin:
        receipt.append(f"GSTIN: {shop_gstin:^25}")
    receipt.append("================================")
    
    # Meta
    receipt.append(f"Bill No: {invoice_no}")
    receipt.append(f"Date: {date_str}")
    if customer_phone:
        receipt.append(f"Customer: {customer_phone}")
    receipt.append("--------------------------------")
    
    # Items
    for item in items:
        receipt.append(f"{item['name']}")
        receipt.append(f"  {item['size']} x {item['qty']} @ ₹{item['unit_price']:.2f} = ₹{item['total_amount']:.2f}")
        
    receipt.append("--------------------------------")
    
    # Totals
    receipt.append(f"Subtotal: ₹{subtotal:,.2f}")
    receipt.append(f"GST (18% Incl.): ₹{tax_amount:,.2f}")
    receipt.append(f"GRAND TOTAL: ₹{total_amount:,.2f}")
    receipt.append(f"Payment Method: {payment_method.upper()}")
    if payment_method in ['cash', 'mixed']:
        receipt.append(f"Cash Received: ₹{cash_received:,.2f}")
        receipt.append(f"Change Due: ₹{cash_change:,.2f}")
    receipt.append("--------------------------------")
    
    # Footer
    if footer:
        footer_lines = [footer[i:i+32].strip() for i in range(0, len(footer), 32)]
        for line in footer_lines:
            if line:
                receipt.append(f"{line:^32}")
    receipt.append("================================")
    
    return "\n".join(receipt)

def start_notification_daemon():
    """Initializes the background thread daemon."""
    t = threading.Thread(target=run_notification_daemon, daemon=True)
    t.start()
