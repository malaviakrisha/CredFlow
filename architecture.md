# CredFlow System Architecture Blueprint
**Version:** 1.0 (Supabase Free Tier Cloud Architecture)  
**Target Platform:** Web (React 18 + Vite + TypeScript, FastAPI + Python, Supabase PostgreSQL & Storage)

---

## 1. System Overview & Cloud Topology

To eliminate compute and storage bottlenecks on local development hardware, CredFlow offloads the database and object storage layers to the **Supabase Free Tier**. The local machine runs only lightweight stateless application services: the FastAPI REST server, Vite frontend dev server, and an on-demand OCR worker.

```mermaid
flowchart TD
    subgraph Client["Frontend Client (Browser)"]
        UI["React 18 + Vite SPA\n(TypeScript, TanStack Query, Tailwind)"]
    end

    subgraph Backend["FastAPI Application Server (Python 3.11+)"]
        API["REST API Layer\n(app/api/v1)"]
        Auth["Auth & Ownership Middleware\n(Argon2id, Session Cookies)"]
        FinEngine["Financial Calculation Engine\n(Pure Python, Decimal Math)"]
        DocService["Document Processing Service\n(PyMuPDF & Tesseract OCR)"]
        ForecastEngine["Forecasting & Insights Engine\n(Moving Average / Scikit-learn)"]
        SQLA["SQLAlchemy 2.0 ORM & Alembic"]
    end

    subgraph Supabase["Supabase Cloud (Free Tier)"]
        Pooler["Supabase Transaction Pooler\n(PgBouncer :6543)"]
        Postgres[("Managed PostgreSQL 15+\n(Tables, Constraints, Indexes, RLS)")]
        Storage["Supabase Storage Engine\n(Private Bucket: 'credflow-documents')"]
    end

    UI <-->|"HTTP/JSON (Strict String Decimals)\nHttpOnly Secure Session Cookies"| API
    API --> Auth
    Auth --> FinEngine
    Auth --> DocService
    Auth --> ForecastEngine
    FinEngine --> SQLA
    DocService --> SQLA
    ForecastEngine --> SQLA
    
    SQLA <-->|"SSL Encrypted Connections"| Pooler
    Pooler <--> Postgres
    
    DocService <-->|"Signed Upload / Download URLs\n(Supabase Storage API)"| Storage
    UI <-->|"Secure Upload / Preview via Signed URL"| Storage
```

---

## 2. Monorepo Directory Structure

The project is structured as a clean, decoupled monorepo:

```text
CredFlow/
├── SKILL.md                          # Persistent project rules and financial instructions
├── architecture.md                   # Full system architecture and database schema
├── implementation_plan.md            # Phased execution checklist for MVP
├── mcp_config.json                   # Postgres MCP server config for remote Supabase DB
├── .env.example                      # Root environment configuration template
├── README.md                         # Project overview and setup instructions
│
├── backend/                          # FastAPI REST API & Core Engine
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                   # FastAPI application factory & lifespan handler
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py             # Pydantic BaseSettings (Supabase credentials, secrets)
│   │   │   ├── database.py           # SQLAlchemy 2.0 engine, SessionLocal, dependency
│   │   │   ├── security.py           # Argon2id password hashing, session tokens, cookies
│   │   │   └── supabase_client.py    # Supabase Python SDK client (Storage operations)
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── deps.py               # Dependency injection (db_session, get_current_user)
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── router.py         # Root v1 APIRouter registering all sub-routers
│   │   │       ├── auth.py           # /api/v1/auth (register, login, logout, me)
│   │   │       ├── clients.py        # /api/v1/clients (CRUD, balance, archives)
│   │   │       ├── projects.py       # /api/v1/projects (CRUD, status, profitability)
│   │   │       ├── invoices.py       # /api/v1/invoices (CRUD, items, status)
│   │   │       ├── payments.py       # /api/v1/payments (record, allocate, reverse)
│   │   │       ├── expenses.py       # /api/v1/expenses (CRUD, allocate, record payment)
│   │   │       ├── documents.py      # /api/v1/documents (upload, OCR status, confirm)
│   │   │       └── analytics.py      # /api/v1/analytics (overview, cash-flow, forecasts)
│   │   ├── models/                   # SQLAlchemy ORM Models
│   │   │   ├── __init__.py
│   │   │   ├── base.py               # DeclarativeBase, TimestampMixin, UUIDMixin
│   │   │   ├── user.py
│   │   │   ├── client.py
│   │   │   ├── project.py
│   │   │   ├── invoice.py
│   │   │   ├── payment.py
│   │   │   ├── expense.py
│   │   │   ├── document.py
│   │   │   ├── forecast.py
│   │   │   └── audit.py
│   │   ├── schemas/                  # Pydantic v2 Models (Request / Response Contracts)
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── client.py
│   │   │   ├── project.py
│   │   │   ├── invoice.py
│   │   │   ├── payment.py
│   │   │   ├── expense.py
│   │   │   ├── document.py
│   │   │   ├── analytics.py
│   │   │   └── common.py             # Pagination, error envelope, Decimal serialization
│   │   ├── services/                 # Pure Business Logic & Domain Engines
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py
│   │   │   ├── client_service.py
│   │   │   ├── project_service.py
│   │   │   ├── invoice_service.py
│   │   │   ├── payment_service.py
│   │   │   ├── expense_service.py
│   │   │   ├── financial_engine.py   # Pure Python Decimal accounting & profitability
│   │   │   ├── document_service.py   # Document upload, storage, and confirmation
│   │   │   ├── ocr_parser.py         # PyMuPDF / Tesseract extraction & heuristics
│   │   │   └── forecast_service.py   # 3-month moving average baseline & insights
│   │   └── workers/                  # Background task runners (FastAPI BackgroundTasks)
│   │       ├── __init__.py
│   │       └── ocr_worker.py
│   ├── alembic/                      # Database Migrations
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   ├── tests/                        # Automated Pytest Suite
│   │   ├── conftest.py
│   │   ├── unit/
│   │   │   ├── test_financial_engine.py
│   │   │   ├── test_invoice_balance.py
│   │   │   └── test_ocr_parser.py
│   │   └── integration/
│   │       ├── test_auth_api.py
│   │       ├── test_payment_allocation.py
│   │       └── test_reconciliation.py
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── requirements.txt
│
└── frontend/                         # Vite + React + TypeScript SPA
    ├── public/
    │   └── favicon.svg
    ├── src/
    │   ├── main.tsx
    │   ├── App.tsx
    │   ├── routes.tsx
    │   ├── api/                      # TanStack Query Hooks & Fetch/Axios Client
    │   │   ├── client.ts             # Base API client with credentials & error parsing
    │   │   ├── auth.ts
    │   │   ├── clients.ts
    │   │   ├── projects.ts
    │   │   ├── invoices.ts
    │   │   ├── payments.ts
    │   │   ├── expenses.ts
    │   │   ├── documents.ts
    │   │   └── analytics.ts
    │   ├── components/               # Reusable UI Design System
    │   │   ├── common/               # Buttons, Inputs, Modals, Badges, Table, Alerts
    │   │   ├── layout/               # Header, Sidebar, Container, UserMenu
    │   │   ├── financial/            # MetricCard, MoneyDisplay, CurrencyBadge
    │   │   └── document/             # FileDropzone, DocumentViewer, ExtractionPreview
    │   ├── pages/                    # Route Screens
    │   │   ├── auth/                 # Login, Register
    │   │   ├── dashboard/            # Main Financial Overview & KPI cards
    │   │   ├── clients/              # Client Directory & Detail
    │   │   ├── projects/             # Project List, New Project, Profitability View
    │   │   ├── invoices/             # Invoice List, Manual Form, Detail
    │   │   ├── payments/             # Payments Register, Allocate Payment Modal
    │   │   ├── expenses/             # Expense Tracker, Project Allocation
    │   │   ├── documents/            # Document Upload & OCR Review Studio
    │   │   └── analytics/            # Cash Flow Trends & Baseline Forecasts
    │   ├── types/                    # TypeScript Interfaces (matching backend schemas)
    │   ├── utils/                    # Formatting (currency INR/Decimal strings, dates)
    │   └── hooks/                    # Custom React hooks (useAuth, useFinancials)
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    └── tailwind.config.js
```

---

## 3. Supabase Cloud Integration Architecture

### 3.1 Managed PostgreSQL Database
- **Connection Strategy**:
  - FastAPI connects to Supabase PostgreSQL using SQLAlchemy with the `psycopg` (or `asyncpg`) driver.
  - Connection mode: **Transaction Pooler (PgBouncer, Port 6543)**. This ensures that concurrent FastAPI requests do not exhaust the 60-connection pool on Supabase Free Tier.
  - SSL Configuration: Enforced with `sslmode=require`.
- **Alembic Migrations**:
  - Run directly against Supabase PostgreSQL using the **Direct Session Connection (Port 5432)** for schema DDL operations that require prepared statements or advisory locks.

### 3.2 Object Storage Strategy (`credflow-documents`)
- **Bucket Creation**: A dedicated private bucket named `credflow-documents` is provisioned on Supabase.
- **Access Patterns**:
  1. **Upload**: Frontend posts the file (`multipart/form-data`) to the FastAPI backend. FastAPI performs signature validation (magic bytes), calculates the SHA-256 hash, and securely uploads to `credflow-documents/{user_id}/{document_id}.pdf` using the Supabase Service Role Key.
  2. **Preview / Download**: When a user views an invoice in the OCR Review Studio, the backend requests a **time-limited Signed URL** (15-minute validity) from Supabase Storage and returns it to the client. Documents are **NEVER** publicly accessible.

### 3.3 Authorization & Row Level Security (RLS)
- CredFlow uses a Defense-in-Depth security model:
  1. **Application Layer**: FastAPI enforces authentication via secure cookies and validates user ownership on every single query (`WHERE user_id = current_user.id`).
  2. **Database Layer (RLS)**: Row Level Security is enabled across all tables in Supabase. Even if direct database access or an unintended query is run, data isolation is guaranteed.

---

## 4. Complete Relational Database Schema (SQL DDL)

Adapted for PostgreSQL 15+ on Supabase:

```sql
-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ==============================================================================
-- 1. USERS TABLE
-- ==============================================================================
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    default_currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_email ON users(email);

-- ==============================================================================
-- 2. CLIENTS TABLE
-- ==============================================================================
CREATE TABLE clients (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(255),
    phone VARCHAR(50),
    billing_address TEXT,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_client_name UNIQUE (user_id, name)
);

CREATE INDEX idx_clients_user_id ON clients(user_id);
CREATE INDEX idx_clients_archived ON clients(user_id, is_archived);

-- ==============================================================================
-- 3. PROJECTS TABLE
-- ==============================================================================
CREATE TYPE project_status AS ENUM ('draft', 'active', 'on_hold', 'completed', 'cancelled');

CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    client_id UUID NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    name VARCHAR(200) NOT NULL,
    description TEXT,
    contract_value NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
    estimated_remaining_costs NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    status project_status NOT NULL DEFAULT 'active',
    start_date DATE,
    end_date DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_contract_value_positive CHECK (contract_value >= 0),
    CONSTRAINT chk_est_costs_positive CHECK (estimated_remaining_costs >= 0)
);

CREATE INDEX idx_projects_user_id ON projects(user_id);
CREATE INDEX idx_projects_client_id ON projects(client_id);
CREATE INDEX idx_projects_status ON projects(user_id, status);

-- ==============================================================================
-- 4. INVOICES TABLE
-- ==============================================================================
CREATE TYPE invoice_status AS ENUM ('draft', 'issued', 'disputed', 'cancelled', 'written_off');

CREATE TABLE invoices (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    client_id UUID NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    invoice_number VARCHAR(100) NOT NULL,
    issue_date DATE NOT NULL,
    due_date DATE NOT NULL,
    subtotal NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
    tax_amount NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
    total_amount NUMERIC(14, 2) NOT NULL,
    status invoice_status NOT NULL DEFAULT 'issued',
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_invoice_number UNIQUE (user_id, invoice_number),
    CONSTRAINT chk_subtotal_positive CHECK (subtotal >= 0),
    CONSTRAINT chk_tax_positive CHECK (tax_amount >= 0),
    CONSTRAINT chk_total_positive CHECK (total_amount >= 0),
    CONSTRAINT chk_due_date_after_issue CHECK (due_date >= issue_date)
);

CREATE INDEX idx_invoices_user_id ON invoices(user_id);
CREATE INDEX idx_invoices_project_id ON invoices(project_id);
CREATE INDEX idx_invoices_client_id ON invoices(client_id);
CREATE INDEX idx_invoices_due_date ON invoices(due_date);

-- ==============================================================================
-- 5. INVOICE ITEMS TABLE
-- ==============================================================================
CREATE TABLE invoice_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    invoice_id UUID NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    quantity NUMERIC(10, 2) NOT NULL DEFAULT 1.00,
    unit_price NUMERIC(14, 2) NOT NULL,
    tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
    total_amount NUMERIC(14, 2) NOT NULL,
    CONSTRAINT chk_qty_positive CHECK (quantity > 0),
    CONSTRAINT chk_unit_price_positive CHECK (unit_price >= 0),
    CONSTRAINT chk_item_total_positive CHECK (total_amount >= 0)
);

CREATE INDEX idx_invoice_items_invoice_id ON invoice_items(invoice_id);

-- ==============================================================================
-- 6. PAYMENTS TABLE
-- ==============================================================================
CREATE TABLE payments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    client_id UUID NOT NULL REFERENCES clients(id) ON DELETE RESTRICT,
    amount NUMERIC(14, 2) NOT NULL,
    payment_date DATE NOT NULL,
    payment_method VARCHAR(50),
    reference_number VARCHAR(100),
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    notes TEXT,
    idempotency_key VARCHAR(100) UNIQUE,
    is_reversed BOOLEAN NOT NULL DEFAULT FALSE,
    reversed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_payment_amount_positive CHECK (amount > 0)
);

CREATE INDEX idx_payments_user_id ON payments(user_id);
CREATE INDEX idx_payments_client_id ON payments(client_id);
CREATE INDEX idx_payments_date ON payments(payment_date);

-- ==============================================================================
-- 7. PAYMENT ALLOCATIONS TABLE
-- ==============================================================================
CREATE TABLE payment_allocations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    payment_id UUID NOT NULL REFERENCES payments(id) ON DELETE RESTRICT,
    invoice_id UUID NOT NULL REFERENCES invoices(id) ON DELETE RESTRICT,
    allocated_amount NUMERIC(14, 2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_payment_invoice UNIQUE (payment_id, invoice_id),
    CONSTRAINT chk_allocated_amount_positive CHECK (allocated_amount > 0)
);

CREATE INDEX idx_allocations_payment_id ON payment_allocations(payment_id);
CREATE INDEX idx_allocations_invoice_id ON payment_allocations(invoice_id);

-- ==============================================================================
-- 8. EXPENSES TABLE
-- ==============================================================================
CREATE TYPE expense_status AS ENUM ('incurred', 'paid', 'partially_paid', 'cancelled');
CREATE TYPE expense_category AS ENUM (
    'subcontractor', 'software_license', 'hosting_cloud',
    'equipment', 'marketing', 'travel', 'office_supplies', 'other'
);

CREATE TABLE expenses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    vendor_name VARCHAR(150) NOT NULL,
    category expense_category NOT NULL DEFAULT 'other',
    description TEXT,
    total_amount NUMERIC(14, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    incurred_date DATE NOT NULL,
    status expense_status NOT NULL DEFAULT 'incurred',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_expense_total_positive CHECK (total_amount > 0)
);

CREATE INDEX idx_expenses_user_id ON expenses(user_id);
CREATE INDEX idx_expenses_incurred_date ON expenses(incurred_date);

-- ==============================================================================
-- 9. EXPENSE ALLOCATIONS TABLE (Project Cost Attribution)
-- ==============================================================================
CREATE TABLE expense_allocations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    expense_id UUID NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    allocated_amount NUMERIC(14, 2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_expense_project UNIQUE (expense_id, project_id),
    CONSTRAINT chk_exp_allocated_positive CHECK (allocated_amount > 0)
);

CREATE INDEX idx_exp_alloc_expense_id ON expense_allocations(expense_id);
CREATE INDEX idx_exp_alloc_project_id ON expense_allocations(project_id);

-- ==============================================================================
-- 10. EXPENSE PAYMENTS TABLE (Cash Outflow)
-- ==============================================================================
CREATE TABLE expense_payments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    expense_id UUID NOT NULL REFERENCES expenses(id) ON DELETE RESTRICT,
    amount NUMERIC(14, 2) NOT NULL,
    paid_date DATE NOT NULL,
    payment_method VARCHAR(50),
    reference_number VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_exp_paid_positive CHECK (amount > 0)
);

CREATE INDEX idx_exp_payments_expense_id ON expense_payments(expense_id);

-- ==============================================================================
-- 11. DOCUMENTS TABLE
-- ==============================================================================
CREATE TYPE document_status AS ENUM (
    'uploaded', 'queued', 'processing', 'needs_review', 'confirmed', 'failed', 'rejected'
);

CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    storage_path VARCHAR(500) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    mime_type VARCHAR(100) NOT NULL,
    sha256_hash VARCHAR(64) NOT NULL,
    status document_status NOT NULL DEFAULT 'uploaded',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_documents_user_id ON documents(user_id);
CREATE INDEX idx_documents_hash ON documents(user_id, sha256_hash);

-- ==============================================================================
-- 12. DOCUMENT EXTRACTIONS TABLE
-- ==============================================================================
CREATE TABLE document_extractions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    extracted_data JSONB NOT NULL,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence_score NUMERIC(5, 2),
    parser_version VARCHAR(50) NOT NULL,
    confirmed_target_type VARCHAR(50),  -- 'invoice' or 'expense'
    confirmed_target_id UUID,
    confirmed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_extractions_document_id ON document_extractions(document_id);

-- ==============================================================================
-- 13. FORECASTS TABLE
-- ==============================================================================
CREATE TABLE forecasts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    target_period VARCHAR(7) NOT NULL, -- e.g. '2026-11'
    predicted_receipts NUMERIC(14, 2) NOT NULL,
    confidence_interval_low NUMERIC(14, 2),
    confidence_interval_high NUMERIC(14, 2),
    method VARCHAR(50) NOT NULL DEFAULT 'moving_average_3',
    is_machine_learning BOOLEAN NOT NULL DEFAULT FALSE,
    history_months_used INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_predicted_positive CHECK (predicted_receipts >= 0)
);

CREATE INDEX idx_forecasts_user_period ON forecasts(user_id, target_period);

-- ==============================================================================
-- 14. AUDIT EVENTS TABLE
-- ==============================================================================
CREATE TABLE audit_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    entity_name VARCHAR(100) NOT NULL,
    entity_id UUID NOT NULL,
    action VARCHAR(50) NOT NULL, -- 'create', 'update', 'reverse', 'archive', 'confirm'
    changes JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(45),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_user_entity ON audit_events(user_id, entity_name, entity_id);
```

---

## 5. Financial Calculation Engine Specification

The financial engine resides strictly in `backend/app/services/financial_engine.py` as deterministic Python functions.

### Mathematical Definitions

1. **Invoice Outstanding Balance**:
   $$\text{Outstanding}(I) = I.\text{total\_amount} - \sum_{A \in \text{Allocations}(I)} A.\text{allocated\_amount}$$
   *Derived Statuses*:
   - `PAID`: Outstanding balance = 0.
   - `PARTIALLY_PAID`: $0 < \text{Outstanding balance} < I.\text{total\_amount}$.
   - `OVERDUE`: Current date > $I.\text{due\_date}$ and Outstanding balance > 0.

2. **Project Financial Snapshot**:
   $$\text{Total Invoiced} = \sum_{I \in \text{ValidInvoices}(P)} I.\text{total\_amount}$$
   $$\text{Cash Received} = \sum_{I \in \text{ValidInvoices}(P)} \sum_{A \in \text{Allocations}(I)} A.\text{allocated\_amount}$$
   $$\text{Costs Incurred} = \sum_{E \in \text{AllocatedExpenses}(P)} E.\text{allocated\_amount}$$
   $$\text{Costs Paid} = \sum_{E \in \text{AllocatedExpenses}(P)} \text{PaidProportion}(E, P)$$
   $$\text{Net Cash Flow}(P) = \text{Cash Received} - \text{Costs Paid}$$
   $$\text{Estimated Profit} = P.\text{contract\_value} - (\text{Costs Incurred} + P.\text{estimated\_remaining\_costs})$$
   $$\text{Profit Margin \%} = \begin{cases} \left(\frac{\text{Estimated Profit}}{P.\text{contract\_value}}\right) \times 100 & \text{if } P.\text{contract\_value} > 0 \\ \text{null} & \text{if } P.\text{contract\_value} \le 0 \end{cases}$$

---

## 6. Document & OCR Pipeline

```mermaid
sequenceDiagram
    autonumber
    actor User as Freelancer (UI)
    participant FastAPI as FastAPI Backend
    participant Supabase as Supabase Storage
    participant Worker as OCR Pipeline
    participant DB as Supabase PostgreSQL

    User->>FastAPI: POST /api/v1/documents (PDF / Image)
    FastAPI->>FastAPI: Validate magic bytes, size (<=10MB), calculate SHA-256
    FastAPI->>DB: Check for duplicate file hash
    FastAPI->>Supabase: Upload private object (credflow-documents/{user_id}/{doc_id}.pdf)
    FastAPI->>DB: Insert Document (status: 'QUEUED')
    FastAPI-->>User: 202 Accepted {document_id, status: 'QUEUED'}

    FastAPI->>Worker: Dispatch Background Task (process_document)
    Worker->>Supabase: Stream raw bytes
    alt Native PDF with text layer
        Worker->>Worker: PyMuPDF extraction (fitz)
    else Scanned PDF or Image
        Worker->>Worker: Tesseract OCR text extraction
    end
    Worker->>Worker: Heuristic regex parser (amounts, dates, invoice numbers)
    Worker->>DB: Insert document_extractions (status: 'NEEDS_REVIEW')
    Worker->>DB: Update documents (status: 'NEEDS_REVIEW')

    User->>FastAPI: GET /api/v1/documents/{id}/extraction
    FastAPI->>Supabase: Generate 15-min Signed URL
    FastAPI-->>User: Return signed URL + extracted candidate fields
    User->>User: Human Review (verify/correct fields in UI)
    User->>FastAPI: POST /api/v1/documents/{id}/confirm {fields, project_id}
    FastAPI->>DB: Atomically insert Invoice / Expense & link target_id
    FastAPI->>DB: Update document status: 'CONFIRMED'
    FastAPI-->>User: 200 OK (Authoritative Invoice Created)
```

---

## 7. Baseline Forecasting Engine

To operate strictly within free tier resources and provide reliable estimates for freelancers without unrealistic ML claims:
- **Default Baseline Algorithm**: 3-Month Trailing Moving Average.
  $$\hat{R}_{t+1} = \frac{R_t + R_{t-1} + R_{t-2}}{3}$$
- **Insufficient History Rule**: If historical payment data $< 3$ months, the engine returns `insufficient_data = true` and prompts the freelancer for manual milestone projections.
- **Rule-Based Insights**:
  1. Overdue client invoices flag.
  2. Client concentration risk (if 1 client represents $> 60\%$ of total revenue).
  3. Expense surge warnings (if monthly expenses exceed $80\%$ of received cash).

