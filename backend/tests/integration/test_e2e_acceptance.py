"""End-to-End Primary Freelancer Acceptance Journey Verification.

Walks through the complete lifecycle:
Register -> Create Client & Project -> Upload Document -> HITL Confirm Invoice ->
Record Partial Payment with Allocation -> Add Shared Expense -> Disburse Outgoing Cash ->
Generate Forecast & Risk Insights -> Full Dashboard Reconciliation.
"""

import io
import fitz
import uuid
from datetime import date, timedelta
from decimal import Decimal
from fastapi.testclient import TestClient

from app.main import app


def test_primary_user_journey_e2e():
    """Complete E2E Freelancer Lifecycle Acceptance Test."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"primary_freelancer_{suffix}@credflow.dev"
    password = "MasterPassword2026!"
    today = date.today()

    # =========================================================================
    # Step 1: User Registration & Session Initialization
    # =========================================================================
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"Freelancer {suffix}",
            "default_currency": "INR",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["user"]["email"] == email
    assert reg_data["user"]["default_currency"] == "INR"

    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == email

    # =========================================================================
    # Step 2: Create Client & Project
    # =========================================================================
    client_res = client.post(
        "/api/v1/clients",
        json={
            "name": f"Acme Global {suffix}",
            "contact_email": f"billing_{suffix}@acme.com",
            "contact_phone": "+91 98765 00000",
            "billing_address": "BKC, Mumbai, Maharashtra 400051",
        },
    )
    assert client_res.status_code == 201
    client_id = client_res.json()["id"]

    project_res = client.post(
        "/api/v1/projects",
        json={
            "client_id": client_id,
            "name": f"Mobile App Platform {suffix}",
            "description": "Cross-platform mobile application",
            "contract_value": "100000.00",
            "currency": "INR",
            "status": "active",
        },
    )
    assert project_res.status_code == 201
    project_id = project_res.json()["id"]

    # =========================================================================
    # Step 3: Upload Financial Document (PDF)
    # =========================================================================
    with fitz.open() as document:
        page = document.new_page()
        page.insert_text((64, 64), "Synthetic invoice fixture\nInvoice No: TEST-001\nTotal Amount: INR 60000.00")
        fake_pdf = document.tobytes()
    upload_res = client.post(
        "/api/v1/documents/upload",
        files={"file": (f"invoice_{suffix}.pdf", io.BytesIO(fake_pdf), "application/pdf")},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["id"]
    assert upload_res.json()["status"] == "needs_review"

    # =========================================================================
    # Step 4: Human-in-the-Loop OCR Confirmation -> Authoritative Invoice
    # =========================================================================
    confirm_res = client.post(
        f"/api/v1/documents/{doc_id}/confirm",
        json={
            "target_type": "invoice",
            "project_id": project_id,
            "invoice_number": f"INV-E2E-{suffix}",
            "total_amount": "60000.00",
            "currency": "INR",
            "issue_date": (today - timedelta(days=5)).isoformat(),
            "due_date": (today + timedelta(days=25)).isoformat(),
            "notes": "Milestone 1 Deliverables",
        },
    )
    assert confirm_res.status_code == 200
    confirm_data = confirm_res.json()
    assert confirm_data["confirmed_target_type"] == "invoice"
    invoice_id = confirm_data["confirmed_target_id"]

    # Verify invoice was created with dynamic status 'issued'
    inv_check = client.get(f"/api/v1/invoices/{invoice_id}")
    assert inv_check.status_code == 200
    assert inv_check.json()["derived_status"] == "ISSUED"
    assert inv_check.json()["total_amount"] == "60000.00"
    assert inv_check.json()["amount_due"] == "60000.00"

    # =========================================================================
    # Step 5: Record Partial Payment (₹30,000.00) with Idempotency Key
    # =========================================================================
    idempotency_key = f"idem-{uuid.uuid4().hex}"
    pay_res = client.post(
        "/api/v1/payments",
        json={
            "client_id": client_id,
            "amount": "30000.00",
            "payment_date": today.isoformat(),
            "payment_method": "bank_transfer",
            "reference_number": f"TXN-E2E-{suffix}",
            "idempotency_key": idempotency_key,
            "allocations": [{"invoice_id": invoice_id, "allocated_amount": "30000.00"}],
        },
    )
    assert pay_res.status_code == 201
    payment_id = pay_res.json()["id"]

    # Verify invoice status dynamically transitioned to 'partially_paid'
    inv_part = client.get(f"/api/v1/invoices/{invoice_id}")
    assert inv_part.status_code == 200
    assert inv_part.json()["derived_status"] == "PARTIALLY_PAID"
    assert inv_part.json()["amount_paid"] == "30000.00"
    assert inv_part.json()["amount_due"] == "30000.00"

    # Duplicate payment submission check (idempotency key protection)
    dup_pay = client.post(
        "/api/v1/payments",
        json={
            "client_id": client_id,
            "amount": "30000.00",
            "payment_date": today.isoformat(),
            "payment_method": "bank_transfer",
            "reference_number": f"TXN-E2E-{suffix}",
            "idempotency_key": idempotency_key,
            "allocations": [{"invoice_id": invoice_id, "allocated_amount": "30000.00"}],
        },
    )
    assert dup_pay.status_code == 201
    assert dup_pay.json()["id"] == payment_id

    # =========================================================================
    # Step 6: Record Expense with Project Split Allocation (₹10,000.00)
    # =========================================================================
    exp_res = client.post(
        "/api/v1/expenses",
        json={
            "vendor_name": "Cloud Services Inc",
            "category": "hosting_cloud",
            "total_amount": "10000.00",
            "incurred_date": today.isoformat(),
            "allocations": [{"project_id": project_id, "allocated_amount": "10000.00"}],
        },
    )
    assert exp_res.status_code == 201
    expense_id = exp_res.json()["id"]
    assert exp_res.json()["derived_status"] == "INCURRED"
    assert exp_res.json()["total_amount"] == "10000.00"

    # =========================================================================
    # Step 7: Record Outgoing Cash Payment (₹5,000.00)
    # =========================================================================
    disb_res = client.post(
        f"/api/v1/expenses/{expense_id}/payments",
        json={"amount": "5000.00", "paid_date": today.isoformat()},
    )
    assert disb_res.status_code == 201
    assert disb_res.json()["amount"] == "5000.00"

    # =========================================================================
    # Step 8: Baseline Forecast & Insights Verification
    # =========================================================================
    forecast_res = client.get("/api/v1/analytics/forecast")
    assert forecast_res.status_code == 200
    assert forecast_res.json()["has_sufficient_data"] is False
    assert forecast_res.json()["history_months_used"] == 0

    insights_res = client.get("/api/v1/analytics/insights")
    assert insights_res.status_code == 200
    # Acme accounts for 100% of receipts -> concentration risk alert present
    conc_alerts = [i for i in insights_res.json()["insights"] if i["category"] == "client_concentration"]
    assert len(conc_alerts) >= 1
    assert f"Acme Global {suffix}" in conc_alerts[0]["title"]

    # =========================================================================
    # Step 9: Full Dashboard Reconciliation Audit
    # =========================================================================
    overview_res = client.get("/api/v1/analytics/overview")
    assert overview_res.status_code == 200
    ov = overview_res.json()

    # Exact mathematical reconciliation checks:
    assert Decimal(ov["total_cash_received"]) == Decimal("30000.00")
    assert Decimal(ov["total_costs_paid"]) == Decimal("5000.00")
    assert Decimal(ov["net_cash_flow"]) == Decimal("25000.00")
    assert Decimal(ov["total_invoiced"]) == Decimal("60000.00")
    assert Decimal(ov["outstanding_receivables"]) == Decimal("30000.00")
    assert Decimal(ov["total_costs_incurred"]) == Decimal("10000.00")
    assert ov["active_projects_count"] == 1
    assert ov["total_clients_count"] == 1

    # Project profitability check
    proj_breakdown = next(p for p in ov["projects"] if str(p["project_id"]) == project_id)
    assert Decimal(proj_breakdown["contract_value"]) == Decimal("100000.00")
    assert Decimal(proj_breakdown["total_invoiced"]) == Decimal("60000.00")
    assert Decimal(proj_breakdown["total_received"]) == Decimal("30000.00")
    assert Decimal(proj_breakdown["costs_incurred"]) == Decimal("10000.00")
    assert Decimal(proj_breakdown["costs_paid"]) == Decimal("5000.00")
    assert Decimal(proj_breakdown["outstanding_invoices"]) == Decimal("30000.00")
    assert Decimal(proj_breakdown["net_cash_flow"]) == Decimal("25000.00")
    # Estimated profit = 100000 - (10000 + 0) = 90000.00
    assert Decimal(proj_breakdown["estimated_total_profit"]) == Decimal("90000.00")
    # Margin = (90000 / 100000) * 100 = 90.00%
    assert Decimal(proj_breakdown["estimated_profit_margin_percent"]) == Decimal("90.00")
