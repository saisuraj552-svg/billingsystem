# LiquorDesk POS 🥃
### Complete Real-World Offline Billing & Inventory Management Software for Karnataka Liquor Shops

LiquorDesk POS is a commercial-grade, fast, stable, and offline-first billing desktop application designed specifically for the high-volume environment of Karnataka wine and liquor stores. Optimized to run seamlessly on low-end shop PCs, it features USB barcode scanner support, custom thermal receipt generation (80mm rolls), local daily database backups, and linear-regression-based stock demand forecasting—all with zero external internet dependencies.

---

## Key Core Features

1. **100% Offline Integrity:** Entire app (styles, SVGs, logic, database) works without internet. Uses Segoe UI / Apple System stack for native UI fonts.
2. **Rapid Cart & Scan Engine:** Captures USB HID barcode keyboard emulation automatically. Processes scans in < 15ms.
3. **Advanced Retail Tax Calculations:** Automated state CGST (9%) and SGST (9%) inclusive splits standard on Karnataka retail item invoices.
4. **Interactive Loyalty Points System:** Tracks customer mobile numbers and awards 1% cashback points credit on checkout.
5. **Static UPI Payment QR Generator:** Automatically computes static BHIM/UPI links for Cashier terminals, rendering scan codes directly on receipts.
6. **Dual Thermal receipt design:** Formatted matching standard 80mm/58mm rolls using `@media print` isolation. Supports reprint ledger duplicates.
7. **Inventory & Restock Controls:** Includes brand metrics, kategorien, low stock amber alerts, transit-damaged writes-offs, and stock flows.
8. **AI Demand Prediction Modul:** Fits a pure Python simple linear regression curve on past 30 days of sales to suggest restocking margins.
9. **Daily Snapshot Auto-Backup:** Backs up database snapshots each calendar date, automatically rotating and keeping the latest 30 snapshots to save disk space.
10. **Operator Shift Logs:** Secures admin actions (CRUD database changes, settings, restoration) behind operator audit trails.

---

## Workspace Structure

```text
billing_system/
│
├── app.py                     # Core Flask Application server (API endpoints, Auth, Forecasting)
├── config.py                  # Directory paths and session configurations
├── db.py                      # Schema definitions, connection hooks, and catalog seed values
├── backup.py                  # Snapshot rotations and database restorers
├── requirements.txt           # Lightweight dependencies list (Flask, Werkzeug)
├── install.bat                # Sandboxed setup launcher
├── run.bat                    # One-click desktop server starter
├── README.md                  # System instruction guidelines
│
├── database/
│   └── liquor_desk.db         # Active SQLite Database (auto-generated)
│
├── backups/                   # Pruned daily database snapshot files
│
├── static/
│   ├── css/
│   │   └── style.css          # Main POS Styling (Dark themes, grids, cards, print-media roll styles)
│   └── js/
│       ├── billing.js         # Scan capturer, keyboard shortcut binds, cart mathematics
│       └── app.js             # General utilities
│
└── templates/
    ├── base.html              # Sidebar framework, SVGs, and system clock
    ├── login.html             # Authorization panel with pre-seeded developer alerts
    ├── dashboard.html         # Revenue analytics, low stock charts, recent sales ledger
    ├── billing.html           # Split-panel retail checkout terminal
    ├── inventory.html         # Live filtered inventory catalogs and modal adjustments
    ├── history.html           # Invoices list ledger, reprints mockup, refund restored
    ├── reports.html           # Cashier shifts, contributions, and CSV exports
    └── settings.html          # Snapshots list, user registry, shop profile editing
```

---

## Installation Guidelines

Getting LiquorDesk POS running on any Windows PC takes under 2 minutes:

1. **Prerequisites:** 
   Download and install Python 3.8+ on Windows: [https://www.python.org/](https://www.python.org/downloads/)
   *Ensure the checkbox **"Add Python to PATH"** is selected during installation!*

2. **Setup:**
   Double-click the **`install.bat`** file. The assistant will automatically:
   - Check your Python environment.
   - Initialize a local Virtual Environment (`venv`) to keep dependencies isolated.
   - Download Flask and associated modules.
   - Generate the active SQLite database and seed realistic Karnataka liquor catalog values.

3. **Start POS Terminal:**
   Double-click the **`run.bat`** file. The system will:
   - Boot the local Flask server on Port 5000.
   - Open your default web browser to the POS Login Screen at: `http://127.0.0.1:5000/login`

---

## Running POS on Another PC (100% Portable)

LiquorDesk POS is designed with fully self-contained relative paths, which means you can transfer it and run it on **any other Windows PC** in under 60 seconds:

1. **Copy Folder:** Simply copy or zip the entire `billing system` folder (including the SQLite database inside `/database/` and your backups inside `/backups/`) and transfer it to the other PC (via USB drive, shared network, etc.).
2. **Install Python:** Ensure the new PC has Python 3.8+ installed (and the *"Add Python to PATH"* box is checked during Python installation).
3. **One-Click Start:** 
   - If it's a completely new PC without dependencies, double-click **`install.bat`** once to sand-box a local virtual environment (`venv`) and set up requirements.
   - Double-click **`run.bat`** to instantly boot the server on Port 5000 and launch your browser checkout terminal!

---

## POS Access Credentials (Admin & Operator Security)

To maximize store protection, pre-seeded default developer credential hints are **hidden from the login screen**. They are pre-seeded in the database on initial install:

*   **Administrator Account (Full Controls, Settings, Backups, Reports, CRUD operators/suppliers):**
    -   *Username:* `admin`
    -   *Password:* `admin123`
*   **Cashier Account (Fast Billing checkout & catalog lookup only):**
    -   *Username:* `cashier`
    -   *Password:* `cashier123`

*Note: The store administrator can easily change these passwords, add new operator accounts (persons), remove accounts, or manage suppliers under the secure settings page (accessible only to logged-in administrators).*

---

## Keyboard Shortcuts

Designed for mouse-free, high-speed retail environments:

*   **`F2`** - Focuses search field in the product catalog.
*   **`F4`** - Focuses customer mobile number input for loyalty lookup.
*   **`F8`** - Cycle active payment methods (Cash, UPI, Card, Mixed).
*   **`F9`** - Submits transaction and displays thermal print mockup.
*   **`+` / `-`** - Increment/Decrement quantity of selected cart item.
*   **`Delete`** - Removes selected item from the shopping cart.
*   **`Enter`** *(Inside Reprint/Checkout success overlay)* - Closes preview receipt, triggers printing, and initializes a clean invoice sheet.

---

## Karnataka-Specific Seed Catalog Includes

The database comes pre-seeded with 25+ popular local and premium brands for immediate demonstration:
-   **Beers:** Kingfisher Premium (650ml), Kingfisher Strong (650ml), Kingfisher Ultra, Tuborg Strong, Budweiser Can (500ml).
-   **Whiskies:** McDowell's No. 1 Quarter (180ml)/Half (375ml)/Full (750ml), Imperial Blue Quarter/Half/Full, Royal Stag Quarter/Full, Signature Rare (750ml), Blenders Pride (750ml), Amrut Single Malt Indian Whisky (750ml), Johnnie Walker Black Label 12 Yrs (750ml).
-   **Rums:** Old Monk XXX Rum Quarter/Half/Full, Bacardi White Rum.
-   **Brandies:** Mansion House Brandy Quarter/Full, Morpheus XO Premium Brandy.
-   **Vodkas:** Magic Moments Remix Quarter/Full, Smirnoff Triple Distilled.

---

## Hardware Configuration (Optional)

1. **Barcode Scanner:** Connect any standard USB HID (keyboard emulation) barcode scanner. No drivers or calibration required. The software automatically captures scans globally.
2. **Thermal Receipt Printer:** Connect any standard 80mm or 58mm POS printer (Epson, TVS, NGX, Retsol, etc.) via USB. In the print dialog, select the printer, set margins to **"None"**, and enable **"Background Graphics"** for perfect layout execution.
