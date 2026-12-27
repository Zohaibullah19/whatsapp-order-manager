"""OrderDesk — WhatsApp Order Manager (Flask app).

Demo-friendly: orders live in memory and reset to the sample shop data on
restart, so the public demo never stores real customer data. For a real
shop deployment, swap the store for SQLite/Postgres (see README).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request, send_file
import io

from .core import (SAMPLE_ORDERS, STATUSES, build_excel_export,
                   build_invoice_pdf, compute_stats, delivery_estimate,
                   validate_order, whatsapp_link, whatsapp_message)

app = Flask(__name__)
_store: list[dict] = []
_counter = [1000]


def _seed():
    _store.clear(); _counter[0] = 1000
    for raw in SAMPLE_ORDERS:
        _add(validate_order(raw))


def _add(order: dict) -> dict:
    _counter[0] += 1
    now = datetime.now(timezone.utc)
    order = {**order, "id": _counter[0], "order_no": f"OD-{_counter[0]}",
             "created_at": now.isoformat(timespec="seconds"),
             "delivery_estimate": delivery_estimate(now)}
    _store.insert(0, order)
    return order


def _public(order: dict) -> dict:
    return {**order, "whatsapp_link": whatsapp_link(order),
            "whatsapp_message": whatsapp_message(order)}


_seed()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify(status="ok", orders=len(_store))


@app.route("/api/orders", methods=["GET"])
def list_orders():
    q = request.args.get("q", "").lower()
    status = request.args.get("status", "")
    orders = _store
    if status in STATUSES:
        orders = [o for o in orders if o["status"] == status]
    if q:
        orders = [o for o in orders if q in " ".join(
            str(o[k]) for k in ("customer_name", "city", "product", "order_no", "phone")).lower()]
    return jsonify(orders=[_public(o) for o in orders],
                   stats=compute_stats(_store))


@app.route("/api/orders", methods=["POST"])
def create_order():
    try:
        order = _add(validate_order(request.get_json(force=True) or {}))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(order=_public(order), stats=compute_stats(_store)), 201


@app.route("/api/orders/<int:order_id>", methods=["PATCH"])
def update_order(order_id):
    order = next((o for o in _store if o["id"] == order_id), None)
    if not order:
        return jsonify(error="Order not found"), 404
    data = request.get_json(force=True) or {}
    if "status" in data:
        if data["status"] not in STATUSES:
            return jsonify(error="Invalid status"), 400
        order["status"] = data["status"]
    if "payment_status" in data:
        if data["payment_status"] not in ("pending", "paid"):
            return jsonify(error="Invalid payment status"), 400
        order["payment_status"] = data["payment_status"]
    return jsonify(order=_public(order), stats=compute_stats(_store))


@app.route("/api/reset", methods=["POST"])
def reset():
    _seed()
    return jsonify(orders=[_public(o) for o in _store],
                   stats=compute_stats(_store))


@app.route("/invoice/<int:order_id>.pdf")
def invoice(order_id):
    order = next((o for o in _store if o["id"] == order_id), None)
    if not order:
        return jsonify(error="Order not found"), 404
    return send_file(io.BytesIO(build_invoice_pdf(order)),
                     mimetype="application/pdf",
                     download_name=f"invoice-{order['order_no']}.pdf",
                     as_attachment=False)


@app.route("/export.xlsx")
def export():
    return send_file(io.BytesIO(build_excel_export(_store)),
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     download_name="orderdesk-orders.xlsx",
                     as_attachment=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
