---
name: credflow-project-rules
description: Persistent architectural, financial, and technical standards for the CredFlow platform.
---

# CredFlow: Engineering & Financial Calculation Skill

## 1. Project Overview & Vision
CredFlow is an AI-powered financial document processing and profitability intelligence platform specifically built for freelancers. It tracks what clients owe, what has actually been received, what professional costs have been incurred and paid, which projects are genuinely profitable, and what future cash flow looks like.

### Core Stack Constraints (100% Free & Open-Source Tier)
- **Frontend**: React 18+, TypeScript, Vite, TailwindCSS, TanStack Query (React Query), React Hook Form, Zod, Lucide React, Chart.js / Recharts.
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic.
- **Database**: Supabase Free Tier Managed PostgreSQL (500MB storage, connection via transaction/session poolers).
- **Object Storage**: Supabase Storage Free Tier (private `credflow-documents` bucket for secure PDF/image document storage).
- **OCR & Document Extraction**: PyMuPDF (`fitz`) for native text-layer PDFs, Tesseract OCR for scans and images. Deterministic regex & layout heuristics for parsing. No paid third-party APIs.
- **Forecasting & ML**: Scikit-learn + baseline statistical models (3-month moving average baseline).

---

## 2. Non-Negotiable Financial Calculation Rules
Financial correctness is the highest-priority constraint in CredFlow. Violations corrupt user business insights and undermine the integrity of the platform.

### Rule 1: Zero-LLM Math Policy
- **NEVER use an LLM for financial arithmetic, totals, margins, cash flow, or balance calculations.**
- LLMs and OCR are solely used to parse raw unformatted text into candidate structured fields.
- All calculations MUST be executed by the deterministic backend calculation engine in Python using explicit arithmetic algorithms.

### Rule 2: Absolute Floating-Point Ban (Strict Decimal & NUMERIC)
- **NEVER use floating-point types (`float`, `DOUBLE PRECISION`, `REAL`) for monetary amounts.**
- Python Backend: Always use `decimal.Decimal` with explicit rounding modes:
  ```python
  from decimal import Decimal, ROUND_HALF_UP

  def round_currency(val: Decimal) -> Decimal:
      return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
  ```
- Database (PostgreSQL): Always use `NUMERIC(14, 2)` (or `DECIMAL(14, 2)`) with non-negative constraints where appropriate (`CHECK (amount >= 0)`).
- JSON Serialization: Always serialize monetary amounts as strings (e.g., `"150000.00"`) in REST API payloads to prevent JavaScript frontend precision loss from IEEE-754 64-bit floating point parsing.

### Rule 3: Strict Accounting & Cash Flow Distinctions
- **Invoices are NOT Cash Received**: An issued invoice is an outstanding receivable (payment request), NEVER cash on hand.
- **Incurred Costs vs. Paid Costs**:
  - `costs_incurred`: Professional liability incurred/owed (accrual basis).
  - `costs_paid`: Actual cash disbursed from the freelancer to vendors/contractors (cash basis).
- **Current Net Cash Flow**:
  $$\text{Net Cash Flow} = \text{Total Cash Received} - \text{Total Costs Paid}$$
- **Estimated Total Profit**:
  $$\text{Estimated Profit} = \text{Expected Revenue} - (\text{Costs Incurred} + \text{Estimated Remaining Costs})$$
- **Profit Margin Percentage**:
  $$\text{Profit Margin} = \left(\frac{\text{Estimated Profit}}{\text{Expected Revenue}}\right) \times 100$$
  *Guard*: If $\text{Expected Revenue} \le 0$, the margin is **undefined (`null`)**. Never divide by zero.

### Rule 4: Payment Allocations & Idempotency
- Incoming client payments can be allocated across one or more invoices.
- Total allocated amount for a payment CANNOT exceed the payment's total value.
- Outstanding balance for an invoice:
  $$\text{Outstanding Balance} = \text{Invoice Total} - \sum \text{Allocated Payments}$$
- Payment reversals must atomically restore the outstanding balance of affected invoices.
- Every payment write and document confirmation mutation MUST support idempotency keys to prevent duplicate submissions from network retries.

### Rule 5: Shared Expense Allocation
- A shared overhead expense (e.g., ₹12,000 tool subscription split evenly across 3 projects) must allocate ₹4,000 to each project without duplicating the business-wide expense total (business total remains ₹12,000).

---

## 3. Architecture & Service Boundaries

### Backend Layering (FastAPI)
1. **API Layer (`app/api/v1/`)**: Handles HTTP requests, authentication context, input validation (Pydantic), and response serialization.
2. **Service Layer (`app/services/`)**: Pure business logic, orchestration, and financial calculations. All state-mutating operations execute within atomic database transactions.
3. **Repository Layer (`app/repositories/`)**: Abstracted database queries and operations using SQLAlchemy 2.0 select statements.
4. **Data Models (`app/models/`)**: SQLAlchemy declarative models mapping directly to Supabase PostgreSQL tables.
5. **Worker Layer (`app/workers/`)**: Asynchronous/background document processing (OCR parsing, thumbnail generation).

### Supabase Free Tier Operating Rules
1. **Connection Pooling**: Use the Supabase Transaction Pooler (port `6543`) with `pgbouncer=true` for stateless API queries to avoid exhausting the free-tier connection limit (typically 60 connections max).
2. **Object Storage**:
   - Bucket `credflow-documents` is strictly **private**.
   - Documents are uploaded directly through backend-verified endpoints or via secure signed URLs.
   - Files are fetched using short-lived signed URLs (15-minute expiration) generated by the Supabase Storage SDK.
3. **Multi-Tenancy & Authorization**:
   - Every single table (except reference lookups) contains `user_id UUID NOT NULL`.
   - Backend APIs MUST enforce `WHERE user_id = current_user.id` on every query and mutation.
   - Never trust client-submitted `user_id`. Always derive it from the authenticated session context.
   - Row Level Security (RLS) is enabled on all tables in Supabase for defense-in-depth.

---

## 4. Document Processing & OCR Standards
1. **Human-in-the-Loop Review**:
   - Raw OCR extraction output is stored in `document_extractions` with status `NEEDS_REVIEW`.
   - Extracted data is NEVER authoritative until explicitly reviewed and confirmed by the user in the UI.
2. **Validation & Quality**:
   - Validate file signatures (magic bytes) to prevent malicious executable uploads masked as PDFs.
   - Max file size: 10 MB.
   - Gracefully handle scanned/rotated PDFs, low-DPI photos, and password-protected files with descriptive user errors.
3. **Duplicate Detection**:
   - Store SHA-256 hash of every uploaded file.
   - Flag potential duplicate files immediately before triggering costly OCR parsing.
   - Flag logical invoice duplicates (same client + same invoice number + same amount).

---

## 5. Coding & Workflow Standards
- **Strict Typing**: All Python code must have comprehensive type hints (`mypy` compatible). All TypeScript code must be strictly typed (`noImplicitAny: true`).
- **Data Integrity**: Never hard delete financial records. Use `is_archived = True` or `status = 'cancelled'` to preserve audit trails.
- **API Error Responses**: Standard JSON error envelopes:
  ```json
  {
    "error": {
      "code": "INSUFFICIENT_FUNDS_ALLOCATION",
      "message": "Allocated sum (50000.00) exceeds payment total (40000.00)",
      "details": {}
    }
  }
  ```
- **Tests Before Code Merging**: Unit tests for financial calculations, invoice balances, multi-invoice allocations, and margin zero-division edge cases are mandatory.

