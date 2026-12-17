"""Integration & Reconciliation tests for the Financial Analytics Overview and Cash Flow Endpoints."""

import uuid
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
from app.main import app


def get_authenticated_user_context():
    """Helper that registers a user, creates a client and a project, returning context."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"freelancer_fin_{suffix}@credflow.dev"
    password = "SecurePassword2026!"

    # 1. Register
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"Financial Freelancer {suffix}",
            "default_currency": "INR",
        },
    )
    assert reg_res.status_code == 201

    # 2. Create Client
    c_res = client.post(
        "/api/v1/clients",
        json={"name": f"Corporate Client {suffix}", "email": f"client_{suffix}@corp.com"},
    )
    assert c_res.status_code == 201
    client_id = c_res.json()["id"]

    # 3. Create Project
    p_res = client.post(
        "/api/v1/projects",
        json={
            "client_id": client_id,
            "name": f"Enterprise App {suffix}",
            "contract_value": "100000.00",
            "estimated_remaining_costs": "10000.00",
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


def test_dashboard_analytics_overview_and_reconciliation():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    client_id = ctx["client_id"]
    project_id = ctx["project_id"]
    today = date.today()

    # 1. Create Invoice of ₹60,000.00
    inv_res = client.post(
        "/api/v1/invoices",
        json={
            "project_id": project_id,
            "invoice_number": f"INV-{uuid.uuid4().hex[:6]}",
            "issue_date": today.isoformat(),
            "due_date": (today + timedelta(days=30)).isoformat(),
            "items": [
                {
                    "description": "Milestone Deliverable",
                    "quantity": "1.00",
                    "unit_price": "60000.00",
                    "tax_rate": "0.00",
                }
            ],
        },
    )
    assert inv_res.status_code == 201
    inv_id = inv_res.json()["id"]

    # 2. Record Payment of ₹35,000.00 allocated to invoice
    pay_res = client.post(
        "/api/v1/payments",
        json={
            "client_id": client_id,
            "amount": "35000.00",
            "payment_date": today.isoformat(),
            "allocations": [{"invoice_id": inv_id, "allocated_amount": "35000.00"}],
        },
    )
    assert pay_res.status_code == 201
    payment_id = pay_res.json()["id"]

    # 3. Record Expense of ₹20,000.00 (Allocate ₹15,000.00 to project, ₹5,000.00 unallocated)
    exp_res = client.post(
        "/api/v1/expenses",
        json={
            "vendor_name": "Cloud Infra Inc",
            "category": "hosting_cloud",
            "total_amount": "20000.00",
            "incurred_date": today.isoformat(),
            "allocations": [{"project_id": project_id, "allocated_amount": "15000.00"}],
        },
    )
    assert exp_res.status_code == 201
    exp_id = exp_res.json()["id"]

    # 4. Record Expense Outgoing Cash Payment of ₹10,000.00
    exp_pay_res = client.post(
        f"/api/v1/expenses/{exp_id}/payments",
        json={
            "amount": "10000.00",
            "paid_date": today.isoformat(),
            "payment_method": "Corporate Card",
        },
    )
    assert exp_pay_res.status_code == 201

    # 5. Fetch Dashboard Overview and Verify Full Financial Reconciliation
    overview_res = client.get("/api/v1/analytics/overview")
    assert overview_res.status_code == 200
    overview = overview_res.json()

    # Cash Received = ₹35,000.00
    assert overview["total_cash_received"] == "35000.00"
    # Costs Paid = ₹10,000.00
    assert overview["total_costs_paid"] == "10000.00"
    # Net Cash Flow = 35000 - 10000 = ₹25,000.00
    assert overview["net_cash_flow"] == "25000.00"
    # Total Invoiced = ₹60,000.00
    assert overview["total_invoiced"] == "60000.00"
    # Outstanding Receivables = 60000 - 35000 = ₹25,000.00
    assert overview["outstanding_receivables"] == "25000.00"
    # Total Costs Incurred = ₹20,000.00
    assert overview["total_costs_incurred"] == "20000.00"
    # Entity counts
    assert overview["active_projects_count"] == 1
    assert overview["total_clients_count"] == 1
    assert overview["currency"] == "INR"

    # Project-level breakdown reconciliation
    assert len(overview["projects"]) == 1
    proj_breakdown = overview["projects"][0]
    assert proj_breakdown["project_id"] == project_id
    assert proj_breakdown["contract_value"] == "100000.00"
    assert proj_breakdown["total_invoiced"] == "60000.00"
    assert proj_breakdown["total_received"] == "35000.00"
    assert proj_breakdown["costs_incurred"] == "15000.00"
    # Proportional costs paid: (15000 / 20000) * 10000 = 7500.00
    assert proj_breakdown["costs_paid"] == "7500.00"
    assert proj_breakdown["outstanding_invoices"] == "25000.00"
    # Project Net Cash Flow = 35000 - 7500 = 27500.00
    assert proj_breakdown["net_cash_flow"] == "27500.00"
    # Estimated Profit = 100000 - (15000 + 10000) = 75000.00
    assert proj_breakdown["estimated_total_profit"] == "75000.00"
    # Margin % = (75000 / 100000) * 100 = 75.00%
    assert proj_breakdown["estimated_profit_margin_percent"] == "75.00"

    # 6. Fetch Cash Flow Summary Endpoint
    cf_res = client.get("/api/v1/analytics/cash-flow")
    assert cf_res.status_code == 200
    cf_data = cf_res.json()
    assert cf_data["total_cash_received"] == "35000.00"
    assert cf_data["total_costs_paid"] == "10000.00"
    assert cf_data["net_cash_flow"] == "25000.00"
    assert cf_data["currency"] == "INR"

    # 7. Reverse Payment & Re-verify Dashboard Ledger Re-adjustment
    rev_res = client.post(f"/api/v1/payments/{payment_id}/reverse")
    assert rev_res.status_code == 200

    overview_after_rev = client.get("/api/v1/analytics/overview").json()
    # Cash received drops to 0.00
    assert overview_after_rev["total_cash_received"] == "0.00"
    # Outstanding receivables restores to full 60000.00
    assert overview_after_rev["outstanding_receivables"] == "60000.00"
    # Net cash flow drops to -10000.00 (0 - 10000)
    assert overview_after_rev["net_cash_flow"] == "-10000.00"

