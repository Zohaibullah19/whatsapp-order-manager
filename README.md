# OrderDesk — WhatsApp Order Manager

Small online shops in Pakistan run on WhatsApp — and on a paper notebook.
Orders arrive in chats, addresses get copied by hand, nobody remembers which
parcel was dispatched, and the customer keeps asking *"mera order kahan hai?"*

**OrderDesk** puts every order in one place: add the order once, move it
through **New → Confirmed → Dispatched → Delivered**, generate the invoice,
export everything to Excel, and message the customer on WhatsApp in one tap
with a ready-made message that matches the order's status.

> *Har order, ek jagah.* — Day 8 of **7 Days of Business Automation**.

![OrderDesk dashboard](docs/screenshot-dashboard.png)
![Orders](docs/screenshot-orders.png)
![Invoice PDF](docs/screenshot-invoice.png)

## Features

- **Dashboard** — total orders, revenue, paid vs payment-pending, average
  order value, orders-by-status / by-city charts, top products by revenue
- **Real Pakistani order fields** — customer name, phone, WhatsApp, city,
  sector/block/area, full address, product, quantity, price, delivery
  charge, total, payment status (Pending/Paid), 3–5 working-day delivery
  estimate
- **Status flow** — New → Confirmed → Dispatched → Delivered (or Cancelled),
  changed inline from the orders table; cancelled orders are excluded from
  revenue automatically
- **One-tap WhatsApp** — official `wa.me` click-to-chat links only (no
  unofficial API, no bulk/automated sending). Each status has its own
  pre-filled customer message; you preview it, open WhatsApp, and press
  send yourself. Pakistani numbers are normalised automatically
  (`0300 1234567` → `923001234567`)
- **Invoice PDF** — branded one-page invoice per order, generated on demand
- **Excel export** — all orders + a sales summary sheet, ready for
  month-end or your accountant
- **Search & filter** by name, city, product, order number or status
- **Urdu/English toggle** for the main headings
- **Safe demo** — fictional sample shop data, in-memory only, resets on
  restart; no real customer data is ever stored by the demo

## Demo

Live demo: https://whatsapp-order-manager-zjal.onrender.com (free tier — the first load may
take ~30s while the demo wakes up). It starts with 8 sample orders for a
fictional shop; add your own test order, change its status, and tap
**WhatsApp** to see the message preview.

## Run locally

```bash
pip install -r requirements.txt
python run.py          # http://127.0.0.1:5000
```

## Tests

```bash
python -m pytest tests -q   # 16 tests
```

Covers phone normalisation, order validation/totals, status-aware WhatsApp
messages and `wa.me` links, dashboard maths (cancelled excluded), invoice
PDF and Excel builders, and the full API (create, status/payment update,
search/filter, downloads).

## Tech stack

Python · Flask · reportlab (invoice PDF) · openpyxl (Excel) ·
vanilla JS/CSS charts (no build step) · pytest

## Project structure

```
whatsapp_orders/
  core.py        # validation, totals, WhatsApp links/messages, stats,
                 # invoice PDF + Excel builders, sample data
  app.py         # Flask routes (orders API, invoice, export, health)
  templates/     # single-page dashboard UI
  static/        # CSS + JS
tests/           # pytest suite (16 tests)
sample_data/     # sample orders CSV
```

## Going to production for a real shop

The demo keeps orders in memory on purpose. For a real shop, swap the
in-memory store in `app.py` for SQLite/PostgreSQL, add a login, and deploy
anywhere Python runs — the core logic (validation, messages, invoice,
export) stays exactly the same.

## License

MIT — see [LICENSE](LICENSE).

Built by **Zohaib Ullah** — Full-Stack Developer (React · Node · Django · Flutter).
