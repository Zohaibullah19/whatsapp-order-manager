"""Core logic for OrderDesk — WhatsApp Order Manager.

Pure functions (validation, totals, WhatsApp links, stats, invoice/Excel
builders) so everything is unit-testable without the web layer.
WhatsApp contact uses official wa.me click-to-chat links only — no
unofficial API, no bulk/automated sending. The shop owner taps, reviews
the pre-filled message in WhatsApp, and sends it themselves.
"""
from __future__ import annotations

import io
import re
from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import quote

STATUSES = ["new", "confirmed", "dispatched", "delivered", "cancelled"]
STATUS_LABELS = {
    "new": "New", "confirmed": "Confirmed", "dispatched": "Dispatched",
    "delivered": "Delivered", "cancelled": "Cancelled",
}
PAYMENT_STATUSES = ["pending", "paid"]
SHOP_NAME = "Noor Mart (Sample Shop)"
DELIVERY_DAYS = (3, 5)


def normalize_pk_phone(raw: str) -> str:
    """Normalize a Pakistani mobile number to international digits (92...).

    Accepts 0300 1234567, +92 300 1234567, 923001234567, 3001234567.
    Raises ValueError for anything that is not a plausible PK mobile.
    """
    digits = re.sub(r"\D", "", str(raw or ""))
    if digits.startswith("0092"):
        digits = digits[4:]
    if digits.startswith("0"):
        digits = "92" + digits[1:]
    elif len(digits) == 10 and digits.startswith("3"):
        digits = "92" + digits
    if not re.fullmatch(r"923\d{9}", digits):
        raise ValueError("Enter a valid Pakistani mobile number, e.g. 0300 1234567")
    return digits


def money(value) -> float:
    try:
        return round(float(str(value).replace(",", "").replace("Rs.", "").strip()), 2)
    except (TypeError, ValueError):
        raise ValueError("Amount must be a number")


def order_total(quantity, price, delivery_charge) -> float:
    return round(int(quantity) * money(price) + money(delivery_charge), 2)


def validate_order(data: dict) -> dict:
    """Validate + normalize an incoming order payload. Raises ValueError."""
    def req(field, label):
        v = str(data.get(field, "")).strip()
        if not v:
            raise ValueError(f"{label} is required")
        return v

    customer = req("customer_name", "Customer name")
    product = req("product", "Product")
    city = req("city", "City")
    address = req("full_address", "Full address")
    phone = normalize_pk_phone(req("phone", "Phone"))
    whatsapp_raw = str(data.get("whatsapp", "")).strip()
    whatsapp = normalize_pk_phone(whatsapp_raw) if whatsapp_raw else phone
    try:
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        raise ValueError("Quantity must be a whole number")
    if quantity < 1 or quantity > 999:
        raise ValueError("Quantity must be between 1 and 999")
    price = money(data.get("price", 0))
    delivery = money(data.get("delivery_charge", 0))
    if price <= 0:
        raise ValueError("Price must be greater than 0")
    if delivery < 0:
        raise ValueError("Delivery charge cannot be negative")
    status = str(data.get("status", "new")).lower()
    if status not in STATUSES:
        raise ValueError(f"Status must be one of: {', '.join(STATUSES)}")
    payment = str(data.get("payment_status", "pending")).lower()
    if payment not in PAYMENT_STATUSES:
        raise ValueError("Payment status must be Pending or Paid")
    return {
        "customer_name": customer, "phone": phone, "whatsapp": whatsapp,
        "city": city, "area": str(data.get("area", "")).strip(),
        "full_address": address, "product": product, "quantity": quantity,
        "price": price, "delivery_charge": delivery,
        "total": order_total(quantity, price, delivery),
        "status": status, "payment_status": payment,
    }


def delivery_estimate(created: datetime) -> str:
    lo = created + timedelta(days=DELIVERY_DAYS[0])
    hi = created + timedelta(days=DELIVERY_DAYS[1])
    return f"{lo:%d %b} – {hi:%d %b %Y}"


def whatsapp_message(order: dict, shop_name: str = SHOP_NAME) -> str:
    """Pre-filled customer message matching the order's current status."""
    name = order["customer_name"].split()[0]
    total = f"Rs. {order['total']:,.0f}"
    item = f"{order['product']} x{order['quantity']}"
    oid = order.get("order_no", "")
    lines = {
        "new": [f"Assalam-o-Alaikum {name}! Thank you for your order at {shop_name}.",
                f"Order {oid}: {item} — Total {total}.",
                "We will confirm your order shortly."],
        "confirmed": [f"Assalam-o-Alaikum {name}! Your order {oid} at {shop_name} is confirmed.",
                      f"{item} — Total {total}.",
                      f"Estimated delivery: {DELIVERY_DAYS[0]}-{DELIVERY_DAYS[1]} working days."],
        "dispatched": [f"Assalam-o-Alaikum {name}! Good news — your order {oid} from {shop_name} has been dispatched.",
                       f"{item} — Total {total}.",
                       f"Estimated delivery: {DELIVERY_DAYS[0]}-{DELIVERY_DAYS[1]} working days. Please keep your phone available."],
        "delivered": [f"Assalam-o-Alaikum {name}! Your order {oid} from {shop_name} has been delivered.",
                      "Thank you for shopping with us. We would love your feedback!"],
        "cancelled": [f"Assalam-o-Alaikum {name}, your order {oid} at {shop_name} has been cancelled.",
                      "Please message us if you would like to place a new order."],
    }
    return "\n".join(lines.get(order["status"], lines["new"]))


def whatsapp_link(order: dict, shop_name: str = SHOP_NAME) -> str:
    number = normalize_pk_phone(order.get("whatsapp") or order["phone"])
    return f"https://wa.me/{number}?text={quote(whatsapp_message(order, shop_name))}"


def compute_stats(orders: list[dict]) -> dict:
    active = [o for o in orders if o["status"] != "cancelled"]
    revenue = sum(o["total"] for o in active)
    paid = sum(o["total"] for o in active if o["payment_status"] == "paid")
    by_status = Counter(o["status"] for o in orders)
    by_city = Counter(o["city"] for o in active)
    by_product = Counter()
    for o in active:
        by_product[o["product"]] += o["total"]
    return {
        "total_orders": len(orders),
        "active_orders": len(active),
        "revenue": round(revenue, 2),
        "paid_amount": round(paid, 2),
        "pending_amount": round(revenue - paid, 2),
        "avg_order_value": round(revenue / len(active), 2) if active else 0,
        "delivered": by_status.get("delivered", 0),
        "by_status": {s: by_status.get(s, 0) for s in STATUSES},
        "by_city": by_city.most_common(6),
        "top_products": by_product.most_common(5),
    }


def build_invoice_pdf(order: dict, shop_name: str = SHOP_NAME) -> bytes:
    """One-page branded invoice PDF (reportlab)."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    green = colors.HexColor("#075e54")
    accent = colors.HexColor("#25d366")
    c.setFillColor(green); c.rect(0, h - 38 * mm, w, 38 * mm, stroke=0, fill=1)
    c.setFillColor(accent); c.circle(22 * mm, h - 19 * mm, 9 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 15)
    c.drawCentredString(22 * mm, h - 21 * mm, "OD")
    c.setFont("Helvetica-Bold", 20); c.drawString(36 * mm, h - 17 * mm, shop_name)
    c.setFont("Helvetica", 10)
    c.drawString(36 * mm, h - 24 * mm, "OrderDesk — WhatsApp Order Manager  |  Har order, ek jagah")
    c.setFont("Helvetica-Bold", 13)
    c.drawRightString(w - 15 * mm, h - 17 * mm, "INVOICE")
    c.setFont("Helvetica", 10)
    c.drawRightString(w - 15 * mm, h - 24 * mm, order.get("order_no", ""))
    c.drawRightString(w - 15 * mm, h - 29 * mm, order.get("created_at", "")[:10])

    y = h - 55 * mm
    c.setFillColor(colors.HexColor("#111827")); c.setFont("Helvetica-Bold", 11)
    c.drawString(15 * mm, y, "Bill to"); y -= 6 * mm
    c.setFont("Helvetica", 10.5)
    for line in [order["customer_name"], f"{order['full_address']}",
                 f"{order['area'] + ', ' if order.get('area') else ''}{order['city']}",
                 f"Phone: +{order['phone']}   WhatsApp: +{order['whatsapp']}"]:
        c.drawString(15 * mm, y, line); y -= 5.5 * mm
    y -= 4 * mm
    # table header
    c.setFillColor(green); c.roundRect(15 * mm, y - 2 * mm, w - 30 * mm, 9 * mm, 2 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 10.5)
    c.drawString(18 * mm, y + 1 * mm, "Product")
    c.drawCentredString(w - 75 * mm, y + 1 * mm, "Qty")
    c.drawRightString(w - 45 * mm, y + 1 * mm, "Unit price")
    c.drawRightString(w - 18 * mm, y + 1 * mm, "Amount")
    y -= 12 * mm
    c.setFillColor(colors.HexColor("#111827")); c.setFont("Helvetica", 10.5)
    c.drawString(18 * mm, y, order["product"][:52])
    c.drawCentredString(w - 75 * mm, y, str(order["quantity"]))
    c.drawRightString(w - 45 * mm, y, f"Rs. {order['price']:,.0f}")
    c.drawRightString(w - 18 * mm, y, f"Rs. {order['quantity'] * order['price']:,.0f}")
    y -= 8 * mm
    c.drawRightString(w - 45 * mm, y, "Delivery")
    c.drawRightString(w - 18 * mm, y, f"Rs. {order['delivery_charge']:,.0f}")
    y -= 4 * mm
    c.setStrokeColor(accent); c.setLineWidth(1.4)
    c.line(w - 85 * mm, y, w - 15 * mm, y); y -= 7 * mm
    c.setFont("Helvetica-Bold", 12.5)
    c.drawRightString(w - 45 * mm, y, "TOTAL")
    c.drawRightString(w - 18 * mm, y, f"Rs. {order['total']:,.0f}")
    y -= 12 * mm
    c.setFont("Helvetica", 10.5)
    c.drawString(15 * mm, y, f"Order status: {STATUS_LABELS[order['status']]}")
    c.drawString(15 * mm, y - 6 * mm, f"Payment status: {order['payment_status'].title()}")
    c.drawString(15 * mm, y - 12 * mm,
                 f"Estimated delivery: {DELIVERY_DAYS[0]}-{DELIVERY_DAYS[1]} working days")
    c.setFont("Helvetica-Oblique", 9.5); c.setFillColor(colors.HexColor("#4b5563"))
    c.drawCentredString(w / 2, 18 * mm, "Thank you for your order! Questions? Message us on WhatsApp.")
    c.drawCentredString(w / 2, 13 * mm, "Generated by OrderDesk — WhatsApp Order Manager")
    c.showPage(); c.save()
    return buf.getvalue()


def build_excel_export(orders: list[dict]) -> bytes:
    """Orders workbook: Orders sheet + Summary sheet (openpyxl)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active; ws.title = "Orders"
    headers = ["Order No", "Date", "Customer", "Phone", "WhatsApp", "City",
               "Sector/Block/Area", "Full Address", "Product", "Qty",
               "Unit Price (Rs.)", "Delivery (Rs.)", "Total (Rs.)",
               "Order Status", "Payment Status"]
    fill = PatternFill("solid", fgColor="075E54")
    for col, head in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=head)
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = fill
    for r, o in enumerate(orders, 2):
        values = [o.get("order_no", ""), o.get("created_at", "")[:10],
                  o["customer_name"], "+" + o["phone"], "+" + o["whatsapp"],
                  o["city"], o.get("area", ""), o["full_address"], o["product"],
                  o["quantity"], o["price"], o["delivery_charge"], o["total"],
                  STATUS_LABELS[o["status"]], o["payment_status"].title()]
        for col, v in enumerate(values, 1):
            ws.cell(row=r, column=col, value=v)
    widths = [12, 12, 20, 15, 15, 14, 18, 34, 26, 6, 15, 14, 13, 14, 14]
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions

    stats = compute_stats(orders)
    s = wb.create_sheet("Summary")
    s["A1"] = "OrderDesk — Sales Summary"; s["A1"].font = Font(bold=True, size=14)
    rows = [("Total orders", stats["total_orders"]),
            ("Active orders (excl. cancelled)", stats["active_orders"]),
            ("Revenue (Rs.)", stats["revenue"]),
            ("Paid (Rs.)", stats["paid_amount"]),
            ("Payment pending (Rs.)", stats["pending_amount"]),
            ("Average order value (Rs.)", stats["avg_order_value"]),
            ("Delivered", stats["delivered"])]
    for i, (label, value) in enumerate(rows, 3):
        s.cell(row=i, column=1, value=label).font = Font(bold=True)
        s.cell(row=i, column=2, value=value)
    s.column_dimensions["A"].width = 36; s.column_dimensions["B"].width = 18
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


SAMPLE_ORDERS = [
    dict(customer_name="Ayesha Khan", phone="0300 1234567", whatsapp="0300 1234567",
         city="Lahore", area="DHA Phase 5", full_address="House 12, Street 4",
         product="Wireless Earbuds Pro", quantity=1, price=3499, delivery_charge=250,
         status="delivered", payment_status="paid"),
    dict(customer_name="Bilal Ahmed", phone="0321 7654321", whatsapp="0321 7654321",
         city="Karachi", area="Gulshan-e-Iqbal Block 7", full_address="Flat 3B, Rose Apartments",
         product="Travel Backpack 25L", quantity=1, price=2899, delivery_charge=300,
         status="dispatched", payment_status="paid"),
    dict(customer_name="Fatima Noor", phone="0333 5550199", whatsapp="0333 5550199",
         city="Islamabad", area="F-11/2", full_address="House 8, Street 21",
         product="LED Desk Lamp", quantity=2, price=1799, delivery_charge=200,
         status="confirmed", payment_status="pending"),
    dict(customer_name="Usman Tariq", phone="0345 9876543", whatsapp="0345 9876543",
         city="Peshawar", area="Hayatabad Phase 3", full_address="House 45, Sector F-6",
         product="Bluetooth Speaker Mini", quantity=1, price=2299, delivery_charge=250,
         status="new", payment_status="pending"),
    dict(customer_name="Hira Shahid", phone="0301 2468135", whatsapp="0301 2468135",
         city="Faisalabad", area="Madina Town", full_address="House 19, Street 2",
         product="Ceramic Mug Set (4)", quantity=3, price=1199, delivery_charge=200,
         status="delivered", payment_status="paid"),
    dict(customer_name="Ali Raza", phone="0312 1357924", whatsapp="0312 1357924",
         city="Multan", area="Cantt", full_address="House 7, Qasim Road",
         product="Cotton Kurta — Large", quantity=2, price=1999, delivery_charge=250,
         status="confirmed", payment_status="paid"),
    dict(customer_name="Mahnoor Aslam", phone="0322 8642097", whatsapp="0322 8642097",
         city="Lahore", area="Johar Town Block H", full_address="House 231, Street 9",
         product="Phone Stand Aluminium", quantity=4, price=749, delivery_charge=150,
         status="new", payment_status="pending"),
    dict(customer_name="Hamza Iqbal", phone="0336 1122334", whatsapp="0336 1122334",
         city="Rawalpindi", area="Bahria Town Phase 4", full_address="House 88, Street 12",
         product="Wireless Earbuds Pro", quantity=2, price=3499, delivery_charge=250,
         status="dispatched", payment_status="pending"),
]
