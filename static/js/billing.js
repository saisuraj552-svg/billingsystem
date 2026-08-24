// ==========================================================================
// LIQUORDESK POS - CORE RETAIL BILLING SYSTEM ENGINE
// ==========================================================================

let allProducts = [];
let cart = [];
let selectedCategory = "";
let loyaltyPoints = 0;
let loyaltyRedeemed = false;
let paymentMethod = "cash";

// DOM References
const searchInput = document.getElementById("pos-product-search");
const catalogGrid = document.getElementById("pos-catalog-grid");
const cartItemsContainer = document.getElementById("pos-cart-items");
const cartCountBadge = document.getElementById("cart-item-count");
const subtotalEl = document.getElementById("bill-subtotal");
const taxEl = document.getElementById("bill-tax");
const discountRow = document.getElementById("points-discount-row");
const discountEl = document.getElementById("bill-discount");
const grandTotalEl = document.getElementById("bill-grand-total");
const checkoutBtn = document.getElementById("checkout-trigger-btn");
const cashMathContainer = document.getElementById("cash-math-container");
const cashReceivedInput = document.getElementById("cash-received");
const cashChangeDueEl = document.getElementById("cash-change-due");
const customerPhoneInput = document.getElementById("customer-phone");
const loyaltyInfoRow = document.getElementById("loyalty-info-row");
const availablePointsEl = document.getElementById("available-points");
const redeemPointsCb = document.getElementById("redeem-points-cb");

// --------------------------------------------------------------------------
// Initialization & Events
// --------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
    fetchProducts();
    setupCategoryFilters();
    setupPaymentSelectors();
    setupKeyboardShortcuts();
    setupBarcodeScannerHID();
    
    // Search input instant search
    searchInput.addEventListener("input", filterCatalog);
    
    // Cash math automatic change calculation
    cashReceivedInput.addEventListener("input", calculateCashChange);
});

// --------------------------------------------------------------------------
// Fetch and Render Catalog
// --------------------------------------------------------------------------
function fetchProducts() {
    fetch("/api/products")
        .then(response => response.json())
        .then(data => {
            allProducts = data;
            renderCatalog(allProducts);
        })
        .catch(err => console.error("Error loading products catalog:", err));
}

function renderCatalog(products) {
    catalogGrid.innerHTML = "";
    
    if (products.length === 0) {
        catalogGrid.innerHTML = `
            <div style="grid-column: span 12; text-align: center; color: var(--text-secondary); padding: 3rem;">
                <p>No active products match your filter criteria.</p>
            </div>
        `;
        return;
    }
    
    products.forEach(prod => {
        const card = document.createElement("div");
        card.className = "product-pos-card animate";
        
        let stockClass = "stock-ok";
        let stockText = `${prod.stock} left`;
        if (prod.stock === 0) {
            stockClass = "stock-empty";
            stockText = "Out of Stock";
        } else if (prod.stock <= prod.low_stock_threshold) {
            stockClass = "stock-low";
            stockText = "Low Stock";
        }
        
        card.innerHTML = `
            <div>
                <div class="product-pos-name">${prod.name}</div>
                <div class="product-pos-brand">${prod.brand}</div>
            </div>
            <div class="product-pos-footer">
                <div class="product-pos-price">₹${prod.selling_price.toFixed(2)}</div>
                <div style="display: flex; flex-direction: column; align-items: flex-end;">
                    <span class="product-pos-size">${prod.bottle_size}</span>
                    <span class="product-pos-stock ${stockClass}">${stockText}</span>
                </div>
            </div>
        `;
        
        // Disable click if out of stock
        if (prod.stock > 0) {
            card.onclick = () => addToCart(prod);
        } else {
            card.style.opacity = "0.5";
            card.style.cursor = "not-allowed";
        }
        
        catalogGrid.appendChild(card);
    });
}

function setupCategoryFilters() {
    const chips = document.querySelectorAll(".category-chip");
    chips.forEach(chip => {
        chip.onclick = (e) => {
            chips.forEach(c => c.classList.remove("active"));
            chip.classList.add("active");
            selectedCategory = chip.getAttribute("data-category");
            filterCatalog();
        };
    });
}

function filterCatalog() {
    const q = searchInput.value.toLowerCase().trim();
    
    const filtered = allProducts.filter(prod => {
        const matchesCategory = selectedCategory === "" || prod.category === selectedCategory;
        
        // Exact barcode check or fuzzy checks
        const matchesQuery = q === "" || 
            prod.barcode === q ||
            prod.name.toLowerCase().includes(q) ||
            prod.brand.toLowerCase().includes(q) ||
            prod.bottle_size.toLowerCase().includes(q);
            
        return matchesCategory && matchesQuery;
    });
    
    renderCatalog(filtered);
}

// --------------------------------------------------------------------------
// Shopping Cart Operations
// --------------------------------------------------------------------------
function addToCart(product) {
    const existing = cart.find(item => item.id === product.id);
    
    if (existing) {
        if (existing.quantity < product.stock) {
            existing.quantity++;
        } else {
            alert(`Cannot exceed available stock of ${product.stock} units.`);
        }
    } else {
        cart.push({
            id: product.id,
            barcode: product.barcode,
            name: product.name,
            brand: product.brand,
            bottle_size: product.bottle_size,
            selling_price: product.selling_price,
            gst_percent: product.gst_percent,
            stock: product.stock,
            quantity: 1
        });
    }
    
    updateCartDisplay();
}

function updateCartQty(id, newQty) {
    const item = cart.find(item => item.id === id);
    if (!item) return;
    
    newQty = parseInt(newQty);
    if (isNaN(newQty) || newQty <= 0) {
        removeFromCart(id);
    } else if (newQty > item.stock) {
        alert(`Insufficient stock. Maximum available: ${item.stock}`);
        item.quantity = item.stock;
    } else {
        item.quantity = newQty;
    }
    updateCartDisplay();
}

function incrementCartItem(id) {
    const item = cart.find(item => item.id === id);
    if (item && item.quantity < item.stock) {
        item.quantity++;
        updateCartDisplay();
    }
}

function decrementCartItem(id) {
    const item = cart.find(item => item.id === id);
    if (item) {
        item.quantity--;
        if (item.quantity <= 0) {
            removeFromCart(id);
        } else {
            updateCartDisplay();
        }
    }
}

function removeFromCart(id) {
    cart = cart.filter(item => item.id !== id);
    updateCartDisplay();
}

function clearCart() {
    cart = [];
    loyaltyPoints = 0;
    loyaltyRedeemed = false;
    loyaltyInfoRow.style.display = "none";
    customerPhoneInput.value = "";
    redeemPointsCb.checked = false;
    updateCartDisplay();
}

function updateCartDisplay() {
    cartCountBadge.textContent = cart.reduce((sum, item) => sum + item.quantity, 0);
    
    if (cart.length === 0) {
        cartItemsContainer.innerHTML = `
            <div style="text-align: center; margin: auto; color: var(--text-secondary); font-size: 0.9rem;">
                <svg style="width: 48px; height: 48px; stroke: var(--text-secondary); fill: none; stroke-width: 1.5; margin-bottom: 0.5rem;" viewBox="0 0 24 24">
                    <circle cx="9" cy="21" r="1" />
                    <circle cx="20" cy="21" r="1" />
                    <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
                </svg>
                <p>Cart is empty. Scan barcode or click items.</p>
            </div>
        `;
        subtotalEl.textContent = "₹0.00";
        taxEl.textContent = "₹0.00";
        grandTotalEl.textContent = "₹0.00";
        discountRow.style.display = "none";
        cashReceivedInput.value = 0;
        calculateCashChange();
        return;
    }
    
    cartItemsContainer.innerHTML = "";
    
    let subtotalSum = 0.0;
    let taxSum = 0.0;
    
    cart.forEach(item => {
        const itemRow = document.createElement("div");
        itemRow.className = "cart-item animate";
        
        const itemTotal = item.selling_price * item.quantity;
        
        // India GST logic (pricing is inclusive of 18% GST standard)
        // Base Price = Total / 1.18
        // Tax Amount = Total - Base
        const itemBase = itemTotal / (1 + (item.gst_percent / 100));
        const itemTax = itemTotal - itemBase;
        
        subtotalSum += itemBase;
        taxSum += itemTax;
        
        itemRow.innerHTML = `
            <div class="cart-item-details">
                <div class="cart-item-name">${item.name}</div>
                <div class="cart-item-meta">${item.brand} | ${item.bottle_size} | ₹${item.selling_price.toFixed(2)}</div>
            </div>
            <div class="cart-item-actions">
                <button class="cart-qty-btn" onclick="decrementCartItem(${item.id})">-</button>
                <input class="cart-qty-input" type="text" value="${item.quantity}" onchange="updateCartQty(${item.id}, this.value)">
                <button class="cart-qty-btn" onclick="incrementCartItem(${item.id})">+</button>
                <span class="cart-item-price">₹${itemTotal.toFixed(2)}</span>
                <button class="cart-item-remove" onclick="removeFromCart(${item.id})" title="Remove item">
                    <svg style="width:14px;height:14px;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <polyline points="3 6 5 6 21 6" />
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                    </svg>
                </button>
            </div>
        `;
        cartItemsContainer.appendChild(itemRow);
    });
    
    let grandTotal = subtotalSum + taxSum;
    let discountAmount = 0.0;
    
    if (loyaltyRedeemed && loyaltyPoints > 0) {
        discountAmount = Math.min(loyaltyPoints, grandTotal);
        grandTotal -= discountAmount;
        discountRow.style.display = "flex";
        discountEl.textContent = `-₹${discountAmount.toFixed(2)}`;
    } else {
        discountRow.style.display = "none";
    }
    
    subtotalEl.textContent = `₹${subtotalSum.toFixed(2)}`;
    taxEl.textContent = `₹${taxSum.toFixed(2)}`;
    grandTotalEl.textContent = `₹${grandTotal.toFixed(2)}`;
    
    // Auto populate cash received to exact grand total if not modified
    if (parseFloat(cashReceivedInput.value) === 0 || parseFloat(cashReceivedInput.value) < grandTotal) {
        cashReceivedInput.value = Math.ceil(grandTotal);
    }
    
    calculateCashChange();
}

// --------------------------------------------------------------------------
// Payment Logic & Cash Calculations
// --------------------------------------------------------------------------
function setupPaymentSelectors() {
    const btns = document.querySelectorAll(".payment-btn");
    btns.forEach(btn => {
        btn.onclick = () => {
            btns.forEach(b => b.classList.remove("active"));
            btn.classList.add("active");
            paymentMethod = btn.getAttribute("data-method");
            
            // Toggle Cash/Change maths display
            if (paymentMethod === "cash" || paymentMethod === "mixed") {
                cashMathContainer.style.display = "grid";
            } else {
                cashMathContainer.style.display = "none";
            }
        };
    });
}

function calculateCashChange() {
    const totalText = grandTotalEl.textContent.replace("₹", "");
    const grandTotal = parseFloat(totalText) || 0.0;
    
    if (paymentMethod !== "cash" && paymentMethod !== "mixed") {
        cashChangeDueEl.textContent = "₹0.00";
        return;
    }
    
    const cashReceived = parseFloat(cashReceivedInput.value) || 0.0;
    const change = Math.max(0.0, cashReceived - grandTotal);
    cashChangeDueEl.textContent = `₹${change.toFixed(2)}`;
}

// --------------------------------------------------------------------------
// Customer Loyalty System
// --------------------------------------------------------------------------
function checkLoyaltyPoints() {
    const phone = customerPhoneInput.value.trim();
    if (phone.length !== 10 || isNaN(phone)) {
        alert("Please enter a valid 10-digit mobile number.");
        return;
    }
    
    fetch(`/api/loyalty/${phone}`)
        .then(res => res.json())
        .then(data => {
            loyaltyPoints = data.points;
            loyaltyInfoRow.style.display = "flex";
            availablePointsEl.textContent = loyaltyPoints;
            
            if (loyaltyPoints > 0) {
                redeemPointsCb.disabled = false;
            } else {
                redeemPointsCb.disabled = true;
                redeemPointsCb.checked = false;
                loyaltyRedeemed = false;
            }
            updateCartDisplay();
        })
        .catch(err => console.error("Error looking up loyalty stats:", err));
}

function toggleLoyaltyRedemption() {
    loyaltyRedeemed = redeemPointsCb.checked;
    updateCartDisplay();
}

// --------------------------------------------------------------------------
// Keyboard Event Listeners & Barcode Parser
// --------------------------------------------------------------------------
function setupKeyboardShortcuts() {
    window.addEventListener("keydown", (e) => {
        // F2: Focus and select Catalog Search
        if (e.key === "F2") {
            e.preventDefault();
            searchInput.focus();
            searchInput.select();
        }
        
        // F4: Focus Mobile Input
        if (e.key === "F4") {
            e.preventDefault();
            customerPhoneInput.focus();
            customerPhoneInput.select();
        }
        
        // F8: Cycle Payment Methods
        if (e.key === "F8") {
            e.preventDefault();
            const btns = document.querySelectorAll(".payment-btn");
            let activeIdx = 0;
            btns.forEach((btn, idx) => {
                if (btn.classList.contains("active")) activeIdx = idx;
            });
            const nextIdx = (activeIdx + 1) % btns.length;
            btns[nextIdx].click();
        }
        
        // F9: Complete Transaction
        if (e.key === "F9") {
            e.preventDefault();
            checkoutBtn.click();
        }
        
        // Enter inside checkout success modal starts a new bill
        if (e.key === "Enter" && document.getElementById("checkout-success-modal").classList.contains("active")) {
            // Check if active element is not the "Print" button to avoid double triggers
            if (document.activeElement !== document.querySelector("#checkout-success-modal .btn-premium-secondary")) {
                e.preventDefault();
                closeSuccessModal();
            }
        }
    });
}

function setupBarcodeScannerHID() {
    // HID emulation keyboard scanner catcher
    let barcodeBuffer = "";
    let lastKeyTime = Date.now();
    
    window.addEventListener("keypress", (e) => {
        const currentTime = Date.now();
        
        // USB Barcode scanners send characters extremely fast (typically < 30ms interval)
        if (currentTime - lastKeyTime < 45) {
            if (e.key !== "Enter") {
                barcodeBuffer += e.key;
            }
        } else {
            // Slow keystrokes. Reset buffer.
            barcodeBuffer = e.key !== "Enter" ? e.key : "";
        }
        lastKeyTime = currentTime;
        
        // Check if barcode buffer is completed by scanner Enter key
        if (e.key === "Enter" && barcodeBuffer.length > 5) {
            e.preventDefault();
            processBarcodeScan(barcodeBuffer);
            barcodeBuffer = "";
        }
    });
}

function processBarcodeScan(barcode) {
    barcode = barcode.trim();
    // Search local product array for the barcode
    const match = allProducts.find(p => p.barcode === barcode);
    
    if (match) {
        if (match.stock > 0) {
            addToCart(match);
            
            // Flash search visual to indicate success
            searchInput.value = "";
            filterCatalog();
            
            // Short tone or notification glow
            const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
            const osc = audioCtx.createOscillator();
            osc.frequency.value = 1400; // high beep
            osc.connect(audioCtx.destination);
            osc.start();
            setTimeout(() => osc.stop(), 80);
        } else {
            alert(`Scanned product '${match.name}' is Out of Stock!`);
        }
    } else {
        // Query the search box with the barcode in case barcode matches custom fields
        searchInput.value = barcode;
        filterCatalog();
    }
}

// --------------------------------------------------------------------------
// Checkout transaction posting
// --------------------------------------------------------------------------
let lastCheckoutData = null;

function submitTransaction() {
    if (cart.length === 0) {
        alert("Cannot checkout: Cart is empty.");
        return;
    }
    
    const totalText = grandTotalEl.textContent.replace("₹", "");
    const grandTotal = parseFloat(totalText) || 0.0;
    
    const cashReceived = parseFloat(cashReceivedInput.value) || 0.0;
    const cashChange = Math.max(0.0, cashReceived - grandTotal);
    
    if (paymentMethod === "cash" && cashReceived < grandTotal) {
        alert("Insufficient cash received. Please enter complete amount.");
        return;
    }
    
    // Disable button to prevent double billing in fast environments
    checkoutBtn.disabled = true;
    checkoutBtn.textContent = "PROCESSING BILL...";
    
    const payload = {
        cart: cart,
        customer_phone: customerPhoneInput.value.trim(),
        payment_method: paymentMethod,
        cash_received: cashReceived,
        cash_change: cashChange,
        points_redeemed: loyaltyRedeemed ? loyaltyPoints : 0
    };
    
    fetch("/api/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    })
    .then(res => res.json())
    .then(data => {
        if (data.error) {
            alert(data.error);
            checkoutBtn.disabled = false;
            checkoutBtn.textContent = "COMPLETE BILL (F9)";
        } else {
            lastCheckoutData = data;
            
            // Refresh product catalog cache to update stocks
            fetchProducts();
            
            // Populate simulated visual screen mockup & print rolls
            renderInvoices(data);
            
            // Trigger auto print or open success receipt modal
            document.getElementById("checkout-success-modal").classList.add("active");
            document.getElementById("btn-next-invoice-autofocus").focus();
        }
    })
    .catch(err => {
        console.error("Checkout post critical error:", err);
        alert("Network failure processing checkout. Reconnect database settings.");
        checkoutBtn.disabled = false;
        checkoutBtn.textContent = "COMPLETE BILL (F9)";
    });
}

function renderInvoices(data) {
    const shop = data.shop_settings;
    const inv = data;
    
    // Generate UPI standard string to print QR on receipt
    // format: upi://pay?pa=GSTIN@upi&pn=SriManjunathaWines&am=BILL_AMOUNT&cu=INR
    const upiPA = shop.shop_gstin ? `${shop.shop_gstin}@upi` : "manjunathawines@upi";
    const upiLink = `upi://pay?pa=${upiPA}&pn=${encodeURIComponent(shop.shop_name)}&am=${inv.total_amount}&cu=INR`;
    
    // Offline simulated screen mockup (Visual glass overlay HTML)
    let mockupHTML = `
        <div style="text-align: center; margin-bottom: 8px;">
            <h3 style="margin: 0; text-transform: uppercase;">${shop.shop_name}</h3>
            <div style="font-size: 0.75rem;">${shop.shop_address}</div>
            <div style="font-size: 0.75rem;">Phone: ${shop.shop_phone}</div>
            <div style="font-size: 0.75rem;">GSTIN: ${shop.shop_gstin}</div>
        </div>
        <div style="border-bottom: 1px dashed black; margin: 6px 0;"></div>
        <div>
            <div><strong>Invoice:</strong> ${inv.invoice_no}</div>
            <div><strong>Date:</strong> ${inv.date}</div>
            <div><strong>Operator:</strong> Cashier Terminal</div>
            ${inv.customer_phone ? `<div><strong>Loyalty Phone:</strong> ${inv.customer_phone}</div>` : ""}
        </div>
        <div style="border-bottom: 1px dashed black; margin: 6px 0;"></div>
        <table style="width: 100%; border-collapse: collapse; font-size: 0.8rem;">
            <thead>
                <tr style="border-bottom: 0.5px solid black;">
                    <th style="text-align: left;">Item</th>
                    <th style="text-align: center;">Qty</th>
                    <th style="text-align: right;">Price</th>
                </tr>
            </thead>
            <tbody>
    `;
    
    inv.items.forEach(item => {
        mockupHTML += `
            <tr>
                <td style="padding: 3px 0;">${item.name} (${item.size})</td>
                <td style="text-align: center; padding: 3px 0;">${item.qty}</td>
                <td style="text-align: right; padding: 3px 0;">₹${item.total_amount.toFixed(2)}</td>
            </tr>
        `;
    });
    
    mockupHTML += `
            </tbody>
        </table>
        <div style="border-bottom: 1px dashed black; margin: 6px 0;"></div>
        <div style="font-size: 0.8rem;">
            <div style="display: flex; justify-content: space-between;"><span>Subtotal (Excl. Tax)</span><span>₹${inv.subtotal.toFixed(2)}</span></div>
            <div style="display: flex; justify-content: space-between;"><span>GST (18% Incl.)</span><span>₹${inv.tax_amount.toFixed(2)}</span></div>
            <div style="display: flex; justify-content: space-between; font-weight: bold; font-size: 0.95rem; border-top: 1px dashed black; padding-top: 4px; margin-top: 4px;">
                <span>GRAND TOTAL</span><span>₹${inv.total_amount.toFixed(2)}</span>
            </div>
        </div>
        <div style="border-bottom: 1px dashed black; margin: 6px 0;"></div>
        <div style="font-size: 0.75rem;">
            <div><strong>Payment Method:</strong> ${inv.payment_method.toUpperCase()}</div>
            ${inv.payment_method === 'cash' || inv.payment_method === 'mixed' ? `
                <div><strong>Cash Received:</strong> ₹${inv.cash_received.toFixed(2)}</div>
                <div><strong>Change Returned:</strong> ₹${inv.cash_change.toFixed(2)}</div>
            ` : ""}
        </div>
        <div style="border-bottom: 1px dashed black; margin: 6px 0;"></div>
        <div style="text-align: center; font-size: 0.75rem; margin-top: 6px;">
            <div>${shop.receipt_footer}</div>
            <div style="font-weight: bold; margin-top: 4px;">POWERED BY LIQUORDESK POS</div>
        </div>
    `;
    
    document.getElementById("receipt-screen-mockup").innerHTML = mockupHTML;
    
    // Standard ESC/POS Web Print Layout (Injecting into thermal-receipt-container)
    let printHTML = `
        <div class="thermal-receipt">
            <div class="thermal-header">
                <div class="thermal-title">${shop.shop_name}</div>
                <div class="thermal-address">${shop.shop_address}</div>
                <div>GSTIN: ${shop.shop_gstin}</div>
                <div>Ph: ${shop.shop_phone}</div>
            </div>
            <div class="thermal-divider"></div>
            <table class="thermal-meta-table">
                <tr><td>Bill No: ${inv.invoice_no}</td><td class="align-right">Cashier Terminal</td></tr>
                <tr><td>Date: ${inv.date}</td><td class="align-right">Pay: ${inv.payment_method.toUpperCase()}</td></tr>
                ${inv.customer_phone ? `<tr><td colspan="2">Loyalty Customer: ${inv.customer_phone}</td></tr>` : ""}
            </table>
            <div class="thermal-divider"></div>
            <table class="thermal-items-table">
                <thead>
                    <tr><th>Item Size</th><th class="align-center">Qty</th><th class="align-right">Total</th></tr>
                </thead>
                <tbody>
    `;
    
    inv.items.forEach(item => {
        printHTML += `
            <tr>
                <td>${item.name}<br><small>${item.size} @ ₹${item.unit_price.toFixed(2)}</small></td>
                <td class="align-center">${item.qty}</td>
                <td class="align-right">₹${item.total_amount.toFixed(2)}</td>
            </tr>
        `;
    });
    
    // Tax breakdown details
    const cgst = inv.tax_amount / 2;
    const sgst = inv.tax_amount / 2;
    
    printHTML += `
                </tbody>
            </table>
            <div class="thermal-divider"></div>
            <div class="thermal-totals">
                <div class="thermal-total-row"><span>Subtotal (Net)</span><span>₹${inv.subtotal.toFixed(2)}</span></div>
                <div class="thermal-total-row"><span>CGST (9%)</span><span>₹${cgst.toFixed(2)}</span></div>
                <div class="thermal-total-row"><span>SGST (9%)</span><span>₹${sgst.toFixed(2)}</span></div>
                <div class="thermal-total-row thermal-grand-total">
                    <span>GRAND TOTAL</span><span>₹${inv.total_amount.toFixed(2)}</span>
                </div>
            </div>
            <div class="thermal-divider"></div>
            <div style="font-size: 8pt; line-height: 1.2;">
                ${inv.payment_method === 'cash' || inv.payment_method === 'mixed' ? `
                    <div>Cash Received: ₹${inv.cash_received.toFixed(2)}</div>
                    <div>Change Returned: ₹${inv.cash_change.toFixed(2)}</div>
                ` : ""}
                <div style="margin-top: 4px; text-transform: uppercase;">GST Inclusive pricing standard.</div>
            </div>
            
            <div class="thermal-divider"></div>
            
            <!-- UPI Static Offline QR Payment Block (simulated via high legibility placeholder) -->
            <div style="text-align: center; margin: 3mm 0; border: 1px dashed black; padding: 2mm;">
                <div style="font-size: 9pt; font-weight: bold; margin-bottom: 1mm;">UPI SCAN TO PAY</div>
                <div style="font-size: 7.5pt; word-break: break-all;">${upiPA}</div>
                <div style="font-size: 9pt; font-weight: bold; margin-top: 1mm;">AMOUNT: ₹${inv.total_amount.toFixed(2)}</div>
            </div>

            <div class="thermal-footer">
                <div>${shop.receipt_footer}</div>
                <div style="font-weight: bold; margin-top: 2mm;">*** POWERED BY LIQUORDESK POS ***</div>
            </div>
        </div>
    `;
    
    document.getElementById("thermal-receipt-container").innerHTML = printHTML;
}

function printReceiptDirectly() {
    window.print();
}

function closeSuccessModal() {
    document.getElementById("checkout-success-modal").classList.remove("active");
    clearCart();
    
    // Re-focus search bar for next scan
    searchInput.focus();
    
    // Re-enable checkout button
    checkoutBtn.disabled = false;
    checkoutBtn.textContent = "COMPLETE BILL (F9)";
}
