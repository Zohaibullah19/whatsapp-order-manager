import io
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from whatsapp_orders.app import app  # noqa: E402
from whatsapp_orders.core import (build_excel_export, build_invoice_pdf,  # noqa: E402
                                  compute_stats, normalize_pk_phone,
                                  validate_order, whatsapp_link,
                                  whatsapp_message)

BASE = dict(customer_name="Test Customer", phone="0300 1234567", whatsapp="",
            city="Lahore", area="DHA", full_address="House 1, Street 2",
            product="Wireless Earbuds Pro", quantity=2, price=3499,
            delivery_charge=250, payment_status="pending")


def test_phone_local_format():
    assert normalize_pk_phone("0300 1234567") == "923001234567"


def test_phone_international_formats():
    assert normalize_pk_phone("+92 300 1234567") == "923001234567"
    assert normalize_pk_phone("923001234567") == "923001234567"
    assert normalize_pk_phone("3001234567") == "923001234567"


def test_phone_invalid_rejected():
    for bad in ["12345", "0300 123", "abcdefghij", ""]:
        with pytest.raises(ValueError):
            normalize_pk_phone(bad)


def test_validate_order_total_and_whatsapp_default():
    o = validate_order(BASE)
    assert o["total"] == 2 * 3499 + 250
    assert o["whatsapp"] == o["phone"] == "923001234567"
    assert o["status"] == "new"


def test_validate_order_missing_fields():
    with pytest.raises(ValueError):
        validate_order({**BASE, "customer_name": ""})
    with pytest.raises(ValueError):
        validate_order({**BASE, "price": 0})
    with pytest.raises(ValueError):
        validate_order({**BASE, "quantity": 0})
    with pytest.raises(ValueError):
        validate_order({**BASE, "payment_status": "cod"})


def test_whatsapp_link_is_wa_me_with_encoded_message():
    o = {**validate_order(BASE), "order_no": "OD-1001", "status": "dispatched"}
    link = whatsapp_link(o)
    assert link.startswith("https://wa.me/923001234567?text=")
    assert "dispatched" in unquote(link)
    assert "OD-1001" in unquote(link)


def test_whatsapp_message_changes_with_status():
    o = {**validate_order(BASE), "order_no": "OD-1001"}
    msgs = {s: whatsapp_message({**o, "status": s})
            for s in ["new", "confirmed", "dispatched", "delivered"]}
    assert len(set(msgs.values())) == 4
    assert "confirmed" in msgs["confirmed"]
    assert "3-5 working days" in msgs["confirmed"]


def test_stats_exclude_cancelled_from_revenue():
    orders = [validate_order(BASE),
              validate_order({**BASE, "status": "cancelled", "price": 1000}),
              validate_order({**BASE, "status": "delivered",
                              "payment_status": "paid", "city": "Karachi"})]
    s = compute_stats(orders)
    assert s["total_orders"] == 3 and s["active_orders"] == 2
    assert s["revenue"] == 2 * 7248
    assert s["paid_amount"] == 7248 and s["pending_amount"] == 7248
    assert s["by_status"]["cancelled"] == 1 and s["delivered"] == 1


def test_invoice_pdf_bytes():
    o = {**validate_order(BASE), "order_no": "OD-1001",
         "created_at": "2026-12-27T11:00:00"}
    pdf = build_invoice_pdf(o)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


def test_excel_export_sheets_and_values():
    o = {**validate_order(BASE), "order_no": "OD-1001",
         "created_at": "2026-12-27T11:00:00"}
    wb = load_workbook(io.BytesIO(build_excel_export([o])))
    assert wb.sheetnames == ["Orders", "Summary"]
    assert wb["Orders"]["A2"].value == "OD-1001"
    assert wb["Orders"]["M2"].value == 7248


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        c.post("/api/reset")
        yield c


def test_api_list_and_stats(client):
    d = client.get("/api/orders").get_json()
    assert len(d["orders"]) == 8
    assert d["stats"]["total_orders"] == 8
    assert all(o["whatsapp_link"].startswith("https://wa.me/92")
               for o in d["orders"])


def test_api_create_order(client):
    r = client.post("/api/orders", json=BASE)
    assert r.status_code == 201
    assert r.get_json()["order"]["total"] == 7248
    assert len(client.get("/api/orders").get_json()["orders"]) == 9


def test_api_create_invalid_order(client):
    r = client.post("/api/orders", json={**BASE, "phone": "123"})
    assert r.status_code == 400 and "mobile" in r.get_json()["error"]


def test_api_status_and_payment_update(client):
    oid = client.get("/api/orders").get_json()["orders"][0]["id"]
    r = client.patch(f"/api/orders/{oid}", json={"status": "dispatched"})
    assert r.get_json()["order"]["status"] == "dispatched"
    assert "dispatched" in r.get_json()["order"]["whatsapp_message"]
    r = client.patch(f"/api/orders/{oid}", json={"payment_status": "paid"})
    assert r.get_json()["order"]["payment_status"] == "paid"
    assert client.patch(f"/api/orders/{oid}",
                        json={"status": "shipped"}).status_code == 400
    assert client.patch("/api/orders/999999",
                        json={"status": "new"}).status_code == 404


def test_api_search_and_filter(client):
    d = client.get("/api/orders?q=lahore").get_json()
    assert d["orders"] and all(o["city"] == "Lahore" for o in d["orders"])
    d = client.get("/api/orders?status=delivered").get_json()
    assert all(o["status"] == "delivered" for o in d["orders"])


def test_invoice_and_export_routes(client):
    oid = client.get("/api/orders").get_json()["orders"][0]["id"]
    r = client.get(f"/invoice/{oid}.pdf")
    assert r.status_code == 200 and r.data.startswith(b"%PDF")
    r = client.get("/export.xlsx")
    assert r.status_code == 200 and r.data[:2] == b"PK"
    assert client.get("/health").get_json()["status"] == "ok"
