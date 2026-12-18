# CredFlow

CredFlow is a freelancer workspace for clients, projects, invoicing, receipts, business expenses, document review and cash reporting. It can run on a local machine with React/Vite, FastAPI, PostgreSQL and optional Tesseract, with no paid service or payment integration.

## Local app

1. Install Python 3.11+ (3.12 verified), Node.js (24 verified), PostgreSQL 15+ and, if you need scanned OCR, Tesseract with the English language pack.
2. Use a **new local database** for evaluation, not existing financial records. Copy the root `.env.example` to `.env`. Set both database URLs to the local database (use the `postgresql+psycopg` dialect), set `APP_ENV=development`, and supply a unique `SECRET_KEY`. Leave Supabase settings unset/placeholder for local documents; they default to a private development directory.
3. Open a shell in `backend`. Create and activate a virtual environment, then run:

   ```text
   python -m pip install -r requirements.txt
   python -m alembic upgrade head
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

4. In another shell (or terminal tab) open `frontend`. Run `npm ci` and `npm run dev`, then open the local Vite URL. The development proxy forwards relative `/api` requests to the backend. See [frontend/LOCAL-SETUP.md](frontend/LOCAL-SETUP.md) for explicit host and CORS configuration.
5. Register a fresh test account and create a synthetic client before exploring invoices, payments, expenses and the dashboard. Never test using a real document in a public/staging environment.

## Database upgrades before deployment

- From `backend`, confirm privately that `DATABASE_URL` and `DIRECT_DATABASE_URL` address the same intended PostgreSQL database and schema. A pooler and a direct connection can have different addresses while pointing to the same database. Set both explicitly; do not rely on the default direct URL. Never paste credentials into a ticket or terminal screenshot.
- For a new, empty database, run `python -m alembic upgrade head` **before** starting the new backend. Confirm that `python -m alembic current` matches `python -m alembic heads`. For a normal versioned upgrade, take a backup, verify the target and current revision, and apply migrations before serving traffic on the new version. `/health` confirms the server answers, not that migrations are current.
- If `alembic current` is blank but the database already has records or tables, stop. Do not reset it, change `alembic_version`, add only the missing column, or blindly stamp or upgrade it. Back it up, restore that backup to a staging database, and compare its tables and constraints with the baseline migration first. A database maintainer can deliberately register the exact matching revision and rehearse the full upgrade on that copy; if it does not match, plan a separate reconciliation. For disposable practice, create a separate empty database and keep the existing one untouched.
- Expense disbursements require `0002_ledger_retry_keys`. It adds the expense-payment retry key and related uniqueness constraints, including changing incoming payment retry keys from global to per workspace. A code update does not apply that migration or repair an existing database. If an expense save returned an error on an older version, check the expense list before entering it again.

## Reproducible tests and build

From `backend` run `python -m pip install -r requirements-test.txt` and `python scripts/test_local.py`. The runner builds a disposable, password-protected PostgreSQL server bound to loopback only, uses a temporary upload directory and placeholder storage settings, applies migrations to that database and stops it on exit. It ignores your existing database URLs. The bundled PostgreSQL dependency must support your system; the runtime app itself does not require that dependency. Plain `python -m pytest tests/unit` runs unit tests without a usable database connection. The guarded runner intentionally excludes the legacy security-audit file; use normal defensive ownership/upload fixtures and isolate any specialist security assessment.

From `frontend`, run `npm run test:browser-contracts` and `npm run build`. These check browser contract logic, TypeScript and the compiled client. Build output is local; nothing is published.

## Finance rules in this revision

- New records use the workspace currency; no exchange rates are inferred. Dashboards do not mix old records in other currencies, and surface an exclusion notice. The individual's project details stay in that project's currency. Archives don't erase the ledger.
- Costs paid come from recorded disbursements; incurred costs remain separate. Closing an expense with payments or cancelling an invoice with active allocations is blocked until reconciled. “Reverse receipt” corrects a recording error, not a real refund. Actual refunds and FX conversion are out of scope.
- Dashboard receivables count issued unpaid balances, not drafts, written-offs or cancelled invoices. Disputes are shown separately. Unallocated incoming cash does not reduce invoice balances.
- Cash Flow shows six calendar months by receipt/paid date; the current month is month-to-date. Phase 9 is a baseline using the three previous completed months. A quiet month inside known coverage is zero, while insufficient history is not guessed. The range describes historical variability, not a guaranteed interval.
- Before applying the schema migration to any existing environment, take a backup and do an explicitly authorized review of existing records, readiness, and rollback. No real data migration or automatic reconciliation is included. Do not add runtime upload artifacts to Git; existing tracked documents require a separate privacy/cleanup decision.
