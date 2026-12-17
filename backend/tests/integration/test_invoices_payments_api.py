"""Integration tests for Invoices and Payments: Decimal math, derived statuses, split allocations, idempotency, and reversals."""

import uuid
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
from app.main import app


def get_authenticated_user_context():
    """Helper that registers a user, creates a client and a project, returning context."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"freelancer_{suffix}@credflow.dev"
    password = "SecurePassword2026!"

    # 1. Register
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

    # 2. Create Client
    c_res = client.post(
        "/api/v1/clients",
        json={"name": f"Client {suffix}", "email": f"client_{suffix}@corp.com"},
    )
    assert c_res.status_code == 201
    client_id = c_res.json()["id"]

    # 3. Create Project
    p_res = client.post(
        "/api/v1/projects",
        json={
            "client_id": client_id,
            "name": f"Project {suffix}",
            "contract_value": "100000.00",
        },
    )
    assert p_res.status_code == 201
    project_id = p_res.json()["id"]

    return {
        "client": client,
        "user_email": email,
        "client_id": client_id,
        "project_id": project_id,
        "suffix": suffix,
    }


def test_invoice_creation_and_decimal_math():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    project_id = ctx["project_id"]
    today = date.today()

    # 1. Date validation (due_date < issue_date must fail)
    invalid_date_payload = {
        "project_id": project_id,
        "invoice_number": f"INV-INV-{uuid.uuid4().hex[:4]}",
        "issue_date": today.isoformat(),
        "due_date": (today - timedelta(days=1)).isoformat(),
        "items": [{"description": "Dev", "quantity": "1.00", "unit_price": "1000.00", "tax_rate": "0.00"}],
    }
    assert client.post("/api/v1/invoices", json=invalid_date_payload).status_code == 422

    # 2. Create valid invoice with 2 items and taxes
    # Item 1: 10 * 2500 = 25000, 18% tax = 4500 -> total 29500.00
    # Item 2: 1 * 5000 = 5000, 0% tax = 0 -> total 5000.00
    # Expected: Subtotal 30000.00, Tax 4500.00, Total 34500.00
    inv_number = f"INV-{ctx['suffix']}-001"
    valid_payload = {
        "project_id": project_id,
        "invoice_number": inv_number,
        "issue_date": today.isoformat(),
        "due_date": (today + timedelta(days=15)).isoformat(),
        "currency": "INR",
        "notes": "Payment terms net 15",
        "items": [
            {
                "description": "Backend API Development",
                "quantity": "10.00",
                "unit_price": "2500.00",
                "tax_rate": "18.00",
            },
            {
                "description": "Setup & Configuration",
                "quantity": "1.00",
                "unit_price": "5000.00",
                "tax_rate": "0.00",
            },
        ],
    }
    create_res = client.post("/api/v1/invoices", json=valid_payload)
    assert create_res.status_code == 201
    inv = create_res.json()
    assert inv["invoice_number"] == inv_number
    assert inv["subtotal"] == "30000.00"
    assert inv["tax_amount"] == "4500.00"
    assert inv["total_amount"] == "34500.00"
    assert inv["derived_status"] == "ISSUED"
    assert inv["amount_paid"] == "0.00"
    assert inv["amount_due"] == "34500.00"
    assert len(inv["items"]) == 2

    # 3. Duplicate invoice number returns 409
    dup_res = client.post("/api/v1/invoices", json=valid_payload)
    assert dup_res.status_code == 409


def test_payment_split_allocations_and_dynamic_statuses():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    client_id = ctx["client_id"]
    project_id = ctx["project_id"]
    today = date.today()

    # Create Invoice 1: Total ₹20,000
    inv1_res = client.post(
        "/api/v1/invoices",
        json={
            "project_id": project_id,
            "invoice_number": f"INV-{uuid.uuid4().hex[:6]}",
            "issue_date": today.isoformat(),
            "due_date": (today + timedelta(days=30)).isoformat(),
            "items": [{"description": "Milestone 1", "quantity": "1.00", "unit_price": "20000.00", "tax_rate": "0.00"}],
        },
    )
    inv1_id = inv1_res.json()["id"]

    # Create Invoice 2: Total ₹30,000
    inv2_res = client.post(
        "/api/v1/invoices",
        json={
            "project_id": project_id,
            "invoice_number": f"INV-{uuid.uuid4().hex[:6]}",
            "issue_date": today.isoformat(),
            "due_date": (today + timedelta(days=30)).isoformat(),
            "items": [{"description": "Milestone 2", "quantity": "1.00", "unit_price": "30000.00", "tax_rate": "0.00"}],
        },
    )
    inv2_id = inv2_res.json()["id"]

    # Test Over-allocation Rejection 1: Allocation exceeds single invoice total
    bad_alloc_payload = {
        "client_id": client_id,
        "amount": "25000.00",
        "payment_date": today.isoformat(),
        "allocations": [{"invoice_id": inv1_id, "allocated_amount": "25000.00"}],
    }
    assert client.post("/api/v1/payments", json=bad_alloc_payload).status_code == 422

    # Test Over-allocation Rejection 2: Total allocations exceed payment amount
    bad_total_alloc = {
        "client_id": client_id,
        "amount": "30000.00",
        "payment_date": today.isoformat(),
        "allocations": [
            {"invoice_id": inv1_id, "allocated_amount": "20000.00"},
            {"invoice_id": inv2_id, "allocated_amount": "20000.00"},  # Sum = 40000 > 30000
        ],
    }
    assert client.post("/api/v1/payments", json=bad_total_alloc).status_code == 422

    # Valid Multi-Invoice Allocation:
    # Single payment of ₹35,000:
    # - ₹20,000 allocated to Invoice 1 (full settlement -> PAID)
    # - ₹10,000 allocated to Invoice 2 (partial settlement -> PARTIALLY_PAID)
    # - ₹5,000 unallocated buffer
    valid_payment_payload = {
        "client_id": client_id,
        "amount": "35000.00",
        "payment_date": today.isoformat(),
        "payment_method": "Bank Transfer (NEFT)",
        "reference_number": "UTR1234567890",
        "allocations": [
            {"invoice_id": inv1_id, "allocated_amount": "20000.00"},
            {"invoice_id": inv2_id, "allocated_amount": "10000.00"},
        ],
    }
    pay_res = client.post("/api/v1/payments", json=valid_payment_payload)
    assert pay_res.status_code == 201
    pay_data = pay_res.json()
    assert pay_data["amount"] == "35000.00"
    assert pay_data["allocated_total"] == "30000.00"
    assert pay_data["unallocated_amount"] == "5000.00"
    assert len(pay_data["allocations"]) == 2

    # Check Invoice 1 status -> PAID
    inv1_updated = client.get(f"/api/v1/invoices/{inv1_id}").json()
    assert inv1_updated["derived_status"] == "PAID"
    assert inv1_updated["amount_paid"] == "20000.00"
    assert inv1_updated["amount_due"] == "0.00"

    # Check Invoice 2 status -> PARTIALLY_PAID
    inv2_updated = client.get(f"/api/v1/invoices/{inv2_id}").json()
    assert inv2_updated["derived_status"] == "PARTIALLY_PAID"
    assert inv2_updated["amount_paid"] == "10000.00"
    assert inv2_updated["amount_due"] == "20000.00"


def test_idempotency_and_payment_reversal():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    client_id = ctx["client_id"]
    project_id = ctx["project_id"]
    today = date.today()

    # Create Invoice of ₹50,000
    inv_res = client.post(
        "/api/v1/invoices",
        json={
            "project_id": project_id,
            "invoice_number": f"INV-{uuid.uuid4().hex[:6]}",
            "issue_date": today.isoformat(),
            "due_date": (today + timedelta(days=10)).isoformat(),
            "items": [{"description": "Complete Milestone", "quantity": "1.00", "unit_price": "50000.00", "tax_rate": "0.00"}],
        },
    )
    inv_id = inv_res.json()["id"]

    # 1. Idempotent Payment Submission
    idempotency_key = f"tx_idem_{uuid.uuid4().hex}"
    pay_payload = {
        "client_id": client_id,
        "amount": "50000.00",
        "payment_date": today.isoformat(),
        "idempotency_key": idempotency_key,
        "allocations": [{"invoice_id": inv_id, "allocated_amount": "50000.00"}],
    }

    first_res = client.post("/api/v1/payments", json=pay_payload)
    assert first_res.status_code == 201
    first_payment_id = first_res.json()["id"]

    # Repeat exact same request with same idempotency_key
    second_res = client.post("/api/v1/payments", json=pay_payload)
    assert second_res.status_code == 201
    # Must return existing payment without duplicating
    assert second_res.json()["id"] == first_payment_id

    # Invoice should be PAID
    assert client.get(f"/api/v1/invoices/{inv_id}").json()["derived_status"] == "PAID"

    # 2. Reverse Payment
    rev_res = client.post(f"/api/v1/payments/{first_payment_id}/reverse")
    assert rev_res.status_code == 200
    assert rev_res.json()["is_reversed"] is True
    assert rev_res.json()["reversed_at"] is not None

    # Invoice balance must be atomically restored to ISSUED with full balance due
    inv_after_rev = client.get(f"/api/v1/invoices/{inv_id}").json()
    assert inv_after_rev["derived_status"] == "ISSUED"
    assert inv_after_rev["amount_paid"] == "0.00"
    assert inv_after_rev["amount_due"] == "50000.00"

    # 3. Double reversal must be rejected with 400
    assert client.post(f"/api/v1/payments/{first_payment_id}/reverse").status_code == 400

