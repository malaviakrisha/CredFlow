"""Integration tests for Baseline Forecasting and Rule-Based Financial Insights API endpoints."""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from fastapi.testclient import TestClient

from app.main import app


def get_user_session():
    """Helper to register and authenticate a fresh user for isolation testing."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"forecaster_{suffix}@credflow.dev"
    password = "SecurePassword2026!"

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"Forecaster {suffix}",
            "default_currency": "INR",
        },
    )
    assert reg.status_code == 201

    return client, suffix


def test_forecast_cold_start_under_3_months():
    """Verify that fewer than 3 completed months correctly triggers cold-start response."""
    client, suffix = get_user_session()

    # 1. Initially 0 payments
    res = client.get("/api/v1/analytics/forecast", params={"reference_date": "2026-09-15"})
    assert res.status_code == 200
    data = res.json()
    assert data["has_sufficient_data"] is False
    assert data["history_months_used"] == 0
    assert data["predicted_receipts"] is None
    assert "Insufficient historical data" in data["message"]

    # 2. Add client, project, invoice, and payment in 1 month only
    c_res = client.post("/api/v1/clients", json={"name": f"Client {suffix}"})
    client_id = c_res.json()["id"]

    p_res = client.post(
        "/api/v1/projects",
        json={"client_id": client_id, "name": "App Dev", "contract_value": "50000.00"},
    )
    project_id = p_res.json()["id"]

    inv_res = client.post(
        "/api/v1/invoices",
        json={
            "project_id": project_id,
            "invoice_number": f"INV-F1-{suffix}",
            "issue_date": "2026-08-01",
            "due_date": "2026-08-15",
            "items": [{"description": "Dev", "quantity": "1.00", "unit_price": "10000.00"}],
        },
    )
    inv_id = inv_res.json()["id"]

    # Payment in 2026-08
    pay_res = client.post(
        "/api/v1/payments",
        json={
            "client_id": client_id,
            "amount": "10000.00",
            "payment_date": "2026-08-10",
            "allocations": [{"invoice_id": inv_id, "allocated_amount": "10000.00"}],
        },
    )
    assert pay_res.status_code == 201

    # Check forecast: 1 month history still triggers cold start
    res2 = client.get("/api/v1/analytics/forecast", params={"reference_date": "2026-09-15"})
    assert res2.status_code == 200
    data2 = res2.json()
    assert data2["has_sufficient_data"] is False
    assert data2["history_months_used"] == 1
    assert data2["predicted_receipts"] is None


def test_forecast_3_month_moving_average_success():
    """Verify baseline forecast when 3 consecutive completed months of receipts exist."""
    client, suffix = get_user_session()

    c_res = client.post("/api/v1/clients", json={"name": f"Corporate {suffix}"})
    client_id = c_res.json()["id"]

    p_res = client.post(
        "/api/v1/projects",
        json={"client_id": client_id, "name": "Long Contract", "contract_value": "150000.00"},
    )
    project_id = p_res.json()["id"]

    # Invoices for 3 different months
    dates_and_amounts = [
        ("2026-06-15", "30000.00", f"INV-M1-{suffix}"),
        ("2026-07-15", "45000.00", f"INV-M2-{suffix}"),
        ("2026-08-15", "45000.00", f"INV-M3-{suffix}"),
    ]

    for p_date, amt, inv_num in dates_and_amounts:
        inv_res = client.post(
            "/api/v1/invoices",
            json={
                "project_id": project_id,
                "invoice_number": inv_num,
                "issue_date": p_date,
                "due_date": p_date,
                "items": [{"description": "Milestone", "quantity": "1.00", "unit_price": amt}],
            },
        )
        inv_id = inv_res.json()["id"]

        pay_res = client.post(
            "/api/v1/payments",
            json={
                "client_id": client_id,
                "amount": amt,
                "payment_date": p_date,
                "allocations": [{"invoice_id": inv_id, "allocated_amount": amt}],
            },
        )
        assert pay_res.status_code == 201

    # Request forecast
    res = client.get("/api/v1/analytics/forecast", params={"reference_date": "2026-09-15"})
    assert res.status_code == 200
    data = res.json()

    assert data["has_sufficient_data"] is True
    assert data["history_months_used"] == 3
    # Mean of (30000 + 45000 + 45000) / 3 = 40000.00
    assert data["predicted_receipts"] == "40000.00"
    assert data["variability_low"] is not None
    assert data["variability_high"] is not None
    assert Decimal(data["variability_low"]) <= Decimal(data["predicted_receipts"])
    assert Decimal(data["variability_high"]) >= Decimal(data["predicted_receipts"])


def test_rule_based_insights_overdue_and_low_margin():
    """Verify rule-based insights for overdue invoices, concentration risk, and low-margin projects."""
    client, suffix = get_user_session()
    today = date.today()

    # 1. Create client & low-margin project (Contract 100,000, incurred expenses 90,000 -> 10% margin < 20%)
    c_res = client.post("/api/v1/clients", json={"name": f"Acme {suffix}"})
    client_id = c_res.json()["id"]

    p_res = client.post(
        "/api/v1/projects",
        json={"client_id": client_id, "name": f"Low Margin Project {suffix}", "contract_value": "100000.00"},
    )
    project_id = p_res.json()["id"]

    # Incur expense of 90,000 allocated to project
    exp_res = client.post(
        "/api/v1/expenses",
        json={
            "vendor_name": "Heavy Subcontractor",
            "category": "subcontractor",
            "total_amount": "90000.00",
            "incurred_date": today.isoformat(),
            "allocations": [{"project_id": project_id, "allocated_amount": "90000.00"}],
        },
    )
    assert exp_res.status_code == 201

    # 2. Create overdue invoice (due 10 days ago, total 25000, unpaid)
    past_due = today - timedelta(days=10)
    inv_res = client.post(
        "/api/v1/invoices",
        json={
            "project_id": project_id,
            "invoice_number": f"INV-OVERDUE-{suffix}",
            "issue_date": (past_due - timedelta(days=15)).isoformat(),
            "due_date": past_due.isoformat(),
            "items": [{"description": "Work", "quantity": "1.00", "unit_price": "25000.00"}],
        },
    )
    assert inv_res.status_code == 201

    # 3. Create client concentration: add another invoice and pay it in full (50,000) for Acme
    inv_paid_res = client.post(
        "/api/v1/invoices",
        json={
            "project_id": project_id,
            "invoice_number": f"INV-PAID-{suffix}",
            "issue_date": today.isoformat(),
            "due_date": today.isoformat(),
            "items": [{"description": "Work", "quantity": "1.00", "unit_price": "50000.00"}],
        },
    )
    inv_paid_id = inv_paid_res.json()["id"]

    pay_res = client.post(
        "/api/v1/payments",
        json={
            "client_id": client_id,
            "amount": "50000.00",
            "payment_date": today.isoformat(),
            "allocations": [{"invoice_id": inv_paid_id, "allocated_amount": "50000.00"}],
        },
    )
    assert pay_res.status_code == 201

    # 4. Fetch Insights
    insights_res = client.get("/api/v1/analytics/insights")
    assert insights_res.status_code == 200
    data = insights_res.json()

    assert data["total_insights"] >= 3
    categories = [i["category"] for i in data["insights"]]
    assert "overdue_invoices" in categories
    assert "client_concentration" in categories
    assert "low_profit_margin" in categories

    # Verify overdue invoice details
    overdue_item = next(i for i in data["insights"] if i["category"] == "overdue_invoices")
    assert f"INV-OVERDUE-{suffix}" in overdue_item["title"]
    assert "10 days" in overdue_item["metric_value"]

    # Verify concentration risk details (100% of revenue from Acme > 60%)
    conc_item = next(i for i in data["insights"] if i["category"] == "client_concentration")
    assert f"Acme {suffix}" in conc_item["title"]
    assert conc_item["severity"] == "critical"  # > 80%

    # Verify low margin details (margin = 10% < 20%)
    margin_item = next(i for i in data["insights"] if i["category"] == "low_profit_margin")
    assert Decimal(margin_item["metric_value"].rstrip("%")) == Decimal("10.00")
    assert margin_item["severity"] == "warning"
