# StockPulse Inventory (Flask)

A clean, SQLite-backed Flask inventory management application with a responsive web UI, stock movement audit trail, CSV export, and JSON REST API.

## Features

- **Dashboard & KPIs**: Total SKUs, units in stock, total inventory valuation, and low/out-of-stock alerts.
- **Search & Filters**: Filter items by SKU, name, location, category, supplier, and stock status.
- **Stock Adjustments**: Quick `+1` / `-1` actions from the dashboard, plus `Stock In`, `Stock Out`, and `Set Exact Count` with audit reasons.
- **Categories & Suppliers**: Manage product groups and vendor contact details with delete protection when items are linked.
- **Movement History & CSV Export**: Track every stock change with before/after counts and export filtered inventory to `inventory_export.csv`.
- **JSON REST API**:
  - `GET /api/products` — list/filter items (`q`, `category_id`, `supplier_id`, `status`)
  - `POST /api/products` — create a product
  - `GET /api/products/<id>` — get a product
  - `PUT|PATCH /api/products/<id>` — update a product
  - `DELETE /api/products/<id>` — delete a product
  - `POST /api/products/<id>/adjust` — adjust stock (`mode`: `in` | `out` | `set`, `amount`, `reason`)
  - `GET /api/summary` — inventory KPI metrics

## Setup & Run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Open `http://127.0.0.1:5000` in your browser. On first launch, sample categories, suppliers, and inventory items are seeded into `inventory.db`.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Production Docker Deployment

Create a `.env` file from `.env.example` and set a strong `SECRET_KEY`, then build and run with Docker Compose:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

Or build and run the standalone multi-stage container image:

```powershell
docker build -t stockpulse-inventory:latest .
docker run -d --name stockpulse-inventory -p 8000:8000 -e SECRET_KEY="your-secret-key" -v inventory_data:/app/data stockpulse-inventory:latest
```

The production container runs Gunicorn as a non-root user (`appuser`) on port `8000`, persists SQLite data in `/app/data/inventory.db`, and exposes a container health check at `GET /health`.
