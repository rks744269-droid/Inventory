# Inventory IQ — Retail Billing & Inventory MVP

A deployable starter application for retail billing workflows: branch setup, product catalogue, customer records, branch stock, invoice creation, indicative GST calculation, automatic stock deduction, payment recording, invoice history and dashboard totals.

## Stack
- FastAPI (Python API + static frontend)
- SQLAlchemy ORM
- SQLite for local evaluation; managed PostgreSQL for deployment
- HTML/CSS/JavaScript frontend

## Run locally (Windows PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000 and API docs at http://127.0.0.1:8000/docs.

## Deploy to Vercel
1. Push this folder to a GitHub repository.
2. Import the repository at https://vercel.com/new.
3. Set the project root to the repository root.
4. Add `DATABASE_URL` in Vercel Project Settings → Environment Variables. Use a managed PostgreSQL provider and its pooled or serverless-compatible connection string. Do not use the local SQLite database for deployed business data.
5. Deploy, then test `/health`, `/docs`, branch creation, product creation, stock setup and a test invoice.

The included `vercel.json` routes requests to the FastAPI ASGI entrypoint. Verify the deployment logs and static asset loading after the first deploy; Vercel platform behavior and configuration can change.

## First-use checklist
1. Create a branch (e.g. Lucknow Store, state code `09`).
2. Add products and their selling price/GST rate.
3. Set opening stock through `POST /api/stock/set` in `/docs` (branch_id, product_id, quantity).
4. Add customers.
5. Create invoices in the UI. Stock is deducted and invoice/payment records are persisted.

## API endpoints
- `GET/POST /api/branches`
- `GET/POST /api/products`
- `POST /api/stock/set`, `GET /api/stock?branch_id=1`
- `GET/POST /api/customers`
- `GET/POST /api/invoices`, `GET /api/invoices/{id}`
- `POST /api/invoices/{id}/payments`
- `GET /api/dashboard`

## Important limitations — not production-certified
This is a functional MVP/foundation, not a finished enterprise or Reliance deployment. It currently has no user login, role-based access, employee/branch permissions, audit trail, Alembic migrations, returns/refunds, purchase receiving, barcode/POS hardware integration, e-invoice/IRN, e-way bills, GST return filing, tax-rounding certification, automated backups, monitoring, rate limiting, or formal security/concurrency/load testing. The GST computation is indicative; validate tax rules and invoice format with a qualified GST professional before commercial use. Add authentication, migrations, audit logging, backups and operational controls before handling real customer or financial data.

For local development, SQLite is used by default. For Vercel or any production hosting, configure PostgreSQL with `DATABASE_URL`. Serverless local files are ephemeral and must not be used as the business database.

## Version 1.1
Set APP_USER and APP_PASSWORD (in .env or Vercel settings) before starting. The database layout changed: use a new, empty database. Old data is not migrated.

## Staff, returns and backups
- APP_USER is the owner login. Create individual staff logins in "Staff & returns"; disable them when people leave.
- Returns: Invoices > Return. This creates a credit note and restores stock. Refund money is not recorded.
- Use HTTPS only. Back up PostgreSQL daily with `pg_dump "$DATABASE_URL" > backup.sql` and test a restore.
- Tests: `pip install -r requirements.txt httpx` then `python tests/test_flow.py`
