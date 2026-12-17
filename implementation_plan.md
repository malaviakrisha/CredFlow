# CredFlow MVP Implementation Plan
**Execution Strategy:** Phased Checklist (100% Free & Open-Source Tier)  
**Database & Storage:** Supabase Cloud Free Tier (No Local PostgreSQL or Local Heavy Daemons)

---

## Phase 0: Workspace, Cloud Provisioning & MCP Setup
- [ ] **0.1 Supabase Project Initialization**
  - Create free-tier Supabase project at [database.new](https://database.new).
  - Retrieve credentials:
    - Transaction Pooler URI (port `6543`) for runtime FastAPI queries (`pgbouncer=true`).
    - Direct Session URI (port `5432`) for Alembic migrations.
    - Project URL and Service Role Key for backend storage access.
- [ ] **0.2 Supabase Storage Configuration**
  - Create a private object storage bucket named `credflow-documents`.
  - Ensure public access is disabled.
- [ ] **0.3 Environment & Config Files**
  - Create `.env.example` and `.env` in root with:
    - `DATABASE_URL` (Supabase Transaction Pooler with `sslmode=require`).
    - `DIRECT_DATABASE_URL` (Supabase Direct Session for Alembic).
    - `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.
    - `SESSION_SECRET_KEY` (generated with `openssl rand -hex 32`).
- [ ] **0.4 MCP Server Verification**
  - Add `mcp_config.json` to configure the Postgres MCP server to connect directly to the Supabase PostgreSQL instance for real-time schema inspection.

---

## Phase 1: Database Foundation & Migrations
- [x] **1.1 Python Backend Environment**
  - Set up `backend/` with `pyproject.toml` and `requirements.txt`:
    - `fastapi`, `uvicorn[standard]`, `pydantic>=2.0`, `pydantic-settings`
    - `sqlalchemy>=2.0`, `alembic`, `psycopg[binary]>=3.1`
    - `argon2-cffi`, `python-multipart`, `supabase>=2.0`
    - `pymupdf>=1.23`, `pytesseract>=0.3.10`
    - `pytest`, `httpx`
- [x] **1.2 Declarative Base & Models Definition**
  - Implement base classes (`Base`, `UUIDMixin`, `TimestampMixin`) in `app/models/base.py`.
  - Implement all 14 entity models in `app/models/`:
    - `user.py`, `client.py`, `project.py`, `invoice.py`, `payment.py`, `expense.py`, `document.py`, `forecast.py`, `audit.py`.
  - Validate all monetary fields use `NUMERIC(14, 2)` and all IDs use `UUID`.
- [x] **1.3 Alembic Remote Migration**
  - Configure `alembic.ini` and `alembic/env.py` to use `DIRECT_DATABASE_URL`.
  - Generate initial migration (`0001_initial_credflow_schema.py`).
  - Run `alembic upgrade head` targeting Supabase.
  - Verify all 14 tables and indexes appear in the Supabase Dashboard Table Editor.

---

## Phase 2: Core Backend Engine & Authentication
- [x] **2.1 Security & Session Management**
  - Implement Argon2id password hashing and verification in `app/core/security.py`.
  - Implement cryptographically signed cookie session handler (HttpOnly, Secure, SameSite=Lax).
- [x] **2.2 Auth Endpoints (`/api/v1/auth`)**
  - `POST /register`: Email normalization, password validation, user creation.
  - `POST /login`: Credential validation, set HttpOnly session cookie.
  - `POST /logout`: Invalidate session cookie.
  - `GET /me`: Return current user profile and default currency.
- [x] **2.3 Dependency Injection & Tenant Isolation**
  - Implement `get_db` session generator with automatic commit/rollback.
  - Implement `get_current_user` dependency in `app/api/deps.py`.
  - Enforce server-side user ownership check across all API routes.

---

## Phase 3: Client & Project Management Modules
- [x] **3.1 Client Management (`/api/v1/clients`)**
  - `POST /clients`: Create client with contact and billing info.
  - `GET /clients`: List active clients with total billed and outstanding balance rollups.
  - `GET /clients/{id}`: Detailed view with linked project history.
  - `PATCH /clients/{id}`: Update info or soft-archive (`is_archived = True`).
- [x] **3.2 Project Management (`/api/v1/projects`)**
  - `POST /projects`: Create project linked to client with contract value and currency.
  - `GET /projects`: List projects with status and date filters.
  - `GET /projects/{id}`: Detailed project overview with invoiced vs received totals.
  - `PATCH /projects/{id}`: Update contract value, remaining costs, or status.

---

## Phase 4: Financial Core - Invoicing & Payments ✅ COMPLETE
- [x] **4.1 Invoicing Engine (`/api/v1/invoices`)**
  - `POST /invoices`: Create invoice with line items, automatic subtotal/tax/total computation.
  - Ensure total cannot be negative; ensure `due_date >= issue_date`.
  - `GET /invoices`: Filter by project, client, status (`issued`, `paid`, `overdue`).
  - Compute payment-derived status dynamically (`PAID`, `PARTIALLY_PAID`, `OVERDUE`).
- [x] **4.2 Payments & Multi-Invoice Allocation (`/api/v1/payments`)**
  - `POST /payments`: Record incoming payment with idempotency key.
  - Implement atomic allocation logic:
    - Ensure $\sum \text{allocated} \le \text{payment.amount}$.
    - Ensure allocated amount to an invoice does not exceed its remaining balance.
  - `POST /payments/{id}/reverse`: Mark payment as reversed and atomically restore invoice balances.
  - Write comprehensive unit tests for split allocations, over-allocation rejections, and reversals.

---

## Phase 5: Expense Management & Project Cost Allocation ✅ COMPLETE
- [x] **5.1 Expense Tracking (`/api/v1/expenses`)**
  - `POST /expenses`: Record business expense (vendor, category, total amount, incurred date).
  - Support categories: `subcontractor`, `software_license`, `hosting_cloud`, etc.
- [x] **5.2 Cost Attribution & Split Allocation**
  - Allow an expense to be allocated across one or more projects (e.g. ₹12,000 tool split across 3 projects = ₹4,000 each).
  - Verify business-wide expense total remains unchanged (no double-counting).
- [x] **5.3 Outgoing Payments (`expense_payments`)**
  - Record actual cash disbursed for incurred expenses to track `costs_paid` vs `costs_incurred`.

---

## Phase 6: Financial Calculation Engine & Reconciliation ✅ COMPLETE
- [x] **6.1 Pure Python Calculation Engine (`financial_engine.py`)**
  - Strictly use `Decimal` with `ROUND_HALF_UP` to two decimal places.
  - Functions:
    - `calculate_outstanding_receivables(invoices, payments)`
    - `calculate_project_profitability(project, invoices, allocations, expenses)`
    - `calculate_net_cash_flow(payments_received, costs_paid)`
    - `calculate_profit_margin(expected_revenue, total_costs)` with zero-division safeguard.
- [x] **6.2 Dashboard Analytics Endpoint (`/api/v1/analytics/overview`)**
  - Return aggregated metrics:
    - Total Cash Received
    - Total Costs Paid
    - Net Cash Flow
    - Outstanding Receivables
    - Active Projects Profitability Breakdown
  - Reconciliation test: ensure all dashboard metrics match underlying transaction sums.

---

## Phase 7: Document Processing & OCR Pipeline ✅ COMPLETE
- [x] **7.1 Supabase Storage Integration**
  - Implement `SupabaseClient` wrapper in `app/core/supabase_client.py`.
  - Upload raw files to `credflow-documents/{user_id}/{doc_id}.pdf`.
  - Generate 15-minute presigned download URLs for secure client previews.
- [x] **7.2 Document Upload & Validation (`/api/v1/documents`)**
  - Validate MIME type (`application/pdf`, `image/jpeg`, `image/png`).
  - Check file signature (magic bytes) and max size (10MB).
  - Calculate SHA-256 hash and detect duplicates.
- [x] **7.3 OCR & Heuristic Extraction Worker**
  - Extract text layer using PyMuPDF (`fitz`) and `pypdf`.
  - Fall back to Tesseract OCR for scans and photos.
  - Regex & heuristic parser for candidate invoice number, date, vendor, total amount, and line items.
  - Store candidates in `document_extractions` with status `NEEDS_REVIEW`.
- [x] **7.4 Human-in-the-Loop Confirmation (`/confirm`)**
  - User reviews document in UI side-by-side with extracted fields.
  - User edits/confirms fields; backend atomically creates authoritative `Invoice` or `Expense`.

---

## Phase 8: Frontend Client MVP (React + Vite + TypeScript) ✅ COMPLETE
- [x] **8.1 Vite Project & UI Foundation**
  - Scaffold `frontend/` with Vite, React 18, TypeScript, TailwindCSS, and Lucide icons.
  - Set up TanStack Query provider, React Router, and Axios client with credential sharing.
- [x] **8.2 Auth Screens**
  - Login and Registration views with Zod form validation.
  - Protected route wrapper with redirect to login.
- [x] **8.3 Dashboard & Financial Overview**
  - KPI Cards: Net Cash Flow, Cash Received, Costs Paid, Outstanding Invoices.
  - Visual charts: Cash flow trends and project profitability comparisons.
- [x] **8.4 Client & Project Workspaces**
  - Client directory with create/edit/archive modals.
  - Project detail page showing contract value, invoiced amount, incurred costs, net profit, and margin.
- [x] **8.5 Invoice & Payment Workspaces**
  - Invoice list with status badges (`Issued`, `Partially Paid`, `Paid`, `Overdue`).
  - Record Payment modal with interactive invoice allocation checkboxes.
  - Payment reversal action restoring invoice balances.
- [x] **8.6 OCR Review Studio**
  - Drag-and-drop document upload with progress bar.
  - Split-screen review: Document preview on left (via Supabase signed URL), editable form on right.
  - Confirmation button to convert extraction into an authoritative record (Invoice or Expense).

---

## Phase 9: Baseline Forecasting & Insights Engine ✅ COMPLETE
- [x] **9.1 3-Month Moving Average Baseline**
  - Compute trailing 3-month receipts average for next-month forecast (`ForecastService.generate_baseline_forecast`).
  - Handle cold start: return `insufficient_data` message when $< 3$ months of history.
- [x] **9.2 Rule-Based Financial Insights**
  - Flag overdue invoices older than due date (`overdue_invoices`).
  - Flag client concentration risk (if one client $> 60\%$ of total revenue) (`client_concentration`).
  - Flag low-margin projects (margin $< 20\%$) (`low_profit_margin`).

---

## Phase 10: Testing, Verification & Final Delivery ✅ COMPLETE
- [x] **10.1 Financial Engine Pytest Suite**
  - Zero-division tests for margins.
  - Decimal precision and rounding verification.
  - Partial payment allocation and reversal tests.
  - Shared expense distribution tests.
- [x] **10.2 Security & Multi-Tenancy Audits**
  - Cross-user data isolation test (User A cannot read/mutate User B records).
  - Malicious upload test (disallowed extensions, oversized files, fake MIME types).
- [x] **10.3 Final End-to-End Acceptance Verification**
  - Complete primary user journey: Register $\rightarrow$ Create Client & Project $\rightarrow$ Upload Invoice $\rightarrow$ Confirm OCR $\rightarrow$ Record Partial Payment $\rightarrow$ Add Expense $\rightarrow$ Check Dashboard Reconciliation.
  - **Full suite result: 41/41 tests PASSED in 7m 07s (exit code 0)**

