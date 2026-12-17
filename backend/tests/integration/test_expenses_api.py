"""Integration tests for Expense Management, Project Split Allocation, and Outgoing Cash Payments."""

import uuid
from datetime import date
import pytest
from fastapi.testclient import TestClient
from app.main import app


def get_authenticated_user_context():
    """Helper that registers a user, creates a client and two projects, returning context."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"freelancer_exp_{suffix}@credflow.dev"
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

    # 3. Create Project A (Contract: ₹100,000)
    p_a_res = client.post(
        "/api/v1/projects",
        json={
            "client_id": client_id,
            "name": f"Project A {suffix}",
            "contract_value": "100000.00",
        },
    )
    assert p_a_res.status_code == 201
    project_a_id = p_a_res.json()["id"]

    # 4. Create Project B (Contract: ₹50,000)
    p_b_res = client.post(
        "/api/v1/projects",
        json={
            "client_id": client_id,
            "name": f"Project B {suffix}",
            "contract_value": "50000.00",
        },
    )
    assert p_b_res.status_code == 201
    project_b_id = p_b_res.json()["id"]

    return {
        "client": client,
        "user_email": email,
        "client_id": client_id,
        "project_a_id": project_a_id,
        "project_b_id": project_b_id,
        "suffix": suffix,
    }


def test_expense_crud_and_validation():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    today = date.today()

    # 1. Validation: negative/zero total_amount must fail
    invalid_amount_payload = {
        "vendor_name": "Office Depot",
        "category": "office_supplies",
        "total_amount": "0.00",
        "incurred_date": today.isoformat(),
    }
    assert client.post("/api/v1/expenses", json=invalid_amount_payload).status_code == 422

    # 2. Validation: empty vendor must fail
    invalid_vendor_payload = {
        "vendor_name": "   ",
        "category": "office_supplies",
        "total_amount": "1500.00",
        "incurred_date": today.isoformat(),
    }
    assert client.post("/api/v1/expenses", json=invalid_vendor_payload).status_code == 422

    # 3. Create valid overhead expense
    valid_payload = {
        "vendor_name": "Amazon Business",
        "category": "office_supplies",
        "description": "Ergonomic chair and desk accessories",
        "total_amount": "12500.00",
        "currency": "INR",
        "incurred_date": today.isoformat(),
    }
    create_res = client.post("/api/v1/expenses", json=valid_payload)
    assert create_res.status_code == 201
    exp = create_res.json()
    assert exp["vendor_name"] == "Amazon Business"
    assert exp["category"] == "office_supplies"
    assert exp["total_amount"] == "12500.00"
    assert exp["allocated_total"] == "0.00"
    assert exp["unallocated_amount"] == "12500.00"
    assert exp["derived_status"] == "INCURRED"
    assert exp["paid_total"] == "0.00"
    assert exp["amount_remaining"] == "12500.00"
    exp_id = exp["id"]

    # 4. Update expense metadata
    update_res = client.patch(
        f"/api/v1/expenses/{exp_id}",
        json={"description": "Updated ergonomic chair"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["description"] == "Updated ergonomic chair"

    # 5. List expenses with category filter
    list_res = client.get("/api/v1/expenses?category=office_supplies")
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) >= 1
    assert any(i["id"] == exp_id for i in items)

    # 6. Soft-cancel expense
    del_res = client.delete(f"/api/v1/expenses/{exp_id}")
    assert del_res.status_code == 200
    exp_after_del = client.get(f"/api/v1/expenses/{exp_id}").json()
    assert exp_after_del["status"] == "cancelled"
    assert exp_after_del["derived_status"] == "CANCELLED"


def test_expense_project_cost_split_allocation():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    proj_a_id = ctx["project_a_id"]
    proj_b_id = ctx["project_b_id"]
    today = date.today()

    # 1. Over-allocation check (allocations sum > total_amount must fail with 422)
    over_alloc_payload = {
        "vendor_name": "JetBrains",
        "category": "software_license",
        "total_amount": "12000.00",
        "incurred_date": today.isoformat(),
        "allocations": [
            {"project_id": proj_a_id, "allocated_amount": "8000.00"},
            {"project_id": proj_b_id, "allocated_amount": "5000.00"},  # Sum = 13000 > 12000
        ],
    }
    assert client.post("/api/v1/expenses", json=over_alloc_payload).status_code == 422

    # 2. Cross-tenant check: attempt to allocate to a non-existent / other user's project
    random_proj_id = str(uuid.uuid4())
    cross_tenant_payload = {
        "vendor_name": "JetBrains",
        "category": "software_license",
        "total_amount": "12000.00",
        "incurred_date": today.isoformat(),
        "allocations": [
            {"project_id": random_proj_id, "allocated_amount": "5000.00"},
        ],
    }
    assert client.post("/api/v1/expenses", json=cross_tenant_payload).status_code == 404

    # 3. Create expense with valid split allocation:
    # Total ₹12,000.00:
    # - ₹4,000.00 to Project A
    # - ₹6,000.00 to Project B
    # - ₹2,000.00 unallocated buffer
    valid_split_payload = {
        "vendor_name": "Figma Enterprise",
        "category": "software_license",
        "description": "Design seat licenses",
        "total_amount": "12000.00",
        "incurred_date": today.isoformat(),
        "allocations": [
            {"project_id": proj_a_id, "allocated_amount": "4000.00"},
            {"project_id": proj_b_id, "allocated_amount": "6000.00"},
        ],
    }
    create_res = client.post("/api/v1/expenses", json=valid_split_payload)
    assert create_res.status_code == 201
    exp = create_res.json()
    assert exp["allocated_total"] == "10000.00"
    assert exp["unallocated_amount"] == "2000.00"
    assert len(exp["allocations"]) == 2
    exp_id = exp["id"]

    # 4. Verify Project A costs_incurred reflects ₹4,000.00
    proj_a_detail = client.get(f"/api/v1/projects/{proj_a_id}").json()
    assert proj_a_detail["costs_incurred"] == "4000.00"

    # 5. Verify Project B costs_incurred reflects ₹6,000.00
    proj_b_detail = client.get(f"/api/v1/projects/{proj_b_id}").json()
    assert proj_b_detail["costs_incurred"] == "6000.00"

    # 6. Re-allocate via PUT /expenses/{id}/allocations:
    # Re-allocate ₹6,000.00 to Project A and ₹6,000.00 to Project B (100% allocated)
    update_alloc_res = client.put(
        f"/api/v1/expenses/{exp_id}/allocations",
        json={
            "allocations": [
                {"project_id": proj_a_id, "allocated_amount": "6000.00"},
                {"project_id": proj_b_id, "allocated_amount": "6000.00"},
            ]
        },
    )
    assert update_alloc_res.status_code == 200
    updated_exp = update_alloc_res.json()
    assert updated_exp["allocated_total"] == "12000.00"
    assert updated_exp["unallocated_amount"] == "0.00"

    # Verify Project A costs_incurred updated to ₹6,000.00
    proj_a_updated = client.get(f"/api/v1/projects/{proj_a_id}").json()
    assert proj_a_updated["costs_incurred"] == "6000.00"


def test_expense_outgoing_cash_payments_and_profitability():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    proj_a_id = ctx["project_a_id"]
    today = date.today()

    # 1. Incur subcontractor expense of ₹20,000 allocated to Project A
    exp_res = client.post(
        "/api/v1/expenses",
        json={
            "vendor_name": "DevContractor LLC",
            "category": "subcontractor",
            "total_amount": "20000.00",
            "incurred_date": today.isoformat(),
            "allocations": [
                {"project_id": proj_a_id, "allocated_amount": "20000.00"},
            ],
        },
    )
    assert exp_res.status_code == 201
    exp_id = exp_res.json()["id"]

    # Initially: costs_incurred = 20000.00, costs_paid = 0.00
    p_before = client.get(f"/api/v1/projects/{proj_a_id}").json()
    assert p_before["costs_incurred"] == "20000.00"
    assert p_before["costs_paid"] == "0.00"

    # 2. Over-payment check (paying ₹25,000 on ₹20,000 expense must fail)
    bad_pay = {
        "amount": "25000.00",
        "paid_date": today.isoformat(),
        "payment_method": "Wire",
    }
    assert client.post(f"/api/v1/expenses/{exp_id}/payments", json=bad_pay).status_code == 422

    # 3. Partial cash disbursement: ₹8,000.00
    part_pay = {
        "amount": "8000.00",
        "paid_date": today.isoformat(),
        "payment_method": "Bank Transfer",
        "reference_number": "TXN_PARTIAL_001",
    }
    part_res = client.post(f"/api/v1/expenses/{exp_id}/payments", json=part_pay)
    assert part_res.status_code == 201
    assert part_res.json()["amount"] == "8000.00"

    # Expense status should be PARTIALLY_PAID
    exp_partial = client.get(f"/api/v1/expenses/{exp_id}").json()
    assert exp_partial["derived_status"] == "PARTIALLY_PAID"
    assert exp_partial["paid_total"] == "8000.00"
    assert exp_partial["amount_remaining"] == "12000.00"

    # Project costs_paid should reflect ₹8,000.00
    p_partial = client.get(f"/api/v1/projects/{proj_a_id}").json()
    assert p_partial["costs_paid"] == "8000.00"

    # 4. Final cash disbursement: ₹12,000.00
    final_pay = {
        "amount": "12000.00",
        "paid_date": today.isoformat(),
        "payment_method": "Bank Transfer",
        "reference_number": "TXN_FINAL_002",
    }
    final_res = client.post(f"/api/v1/expenses/{exp_id}/payments", json=final_pay)
    assert final_res.status_code == 201

    # Expense status should now be PAID
    exp_full = client.get(f"/api/v1/expenses/{exp_id}").json()
    assert exp_full["derived_status"] == "PAID"
    assert exp_full["paid_total"] == "20000.00"
    assert exp_full["amount_remaining"] == "0.00"

    # Project costs_paid should now reflect ₹20,000.00
    p_full = client.get(f"/api/v1/projects/{proj_a_id}").json()
    assert p_full["costs_paid"] == "20000.00"
    # Net cash flow = received (0) - paid (20000) = -20000.00
    assert p_full["net_cash_flow"] == "-20000.00"

    # 5. List payments for this expense
    payments_list = client.get(f"/api/v1/expenses/{exp_id}/payments").json()
    assert len(payments_list) == 2

