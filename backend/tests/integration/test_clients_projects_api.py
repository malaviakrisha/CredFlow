"""Integration tests for Clients and Projects APIs: CRUD, soft-archiving, profitability, and multi-tenancy."""

import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app


def get_authenticated_client():
    """Helper that registers a unique user and returns an authenticated TestClient."""
    client = TestClient(app)
    unique_suffix = uuid.uuid4().hex[:8]
    email = f"freelancer_{unique_suffix}@credflow.dev"
    password = "SecurePassword2026!"

    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"Freelancer {unique_suffix}",
            "default_currency": "INR",
        },
    )
    assert res.status_code == 201
    return client


def test_client_crud_and_soft_archive():
    client = get_authenticated_client()

    # 1. Create client
    client_payload = {
        "name": f"Acme Corp {uuid.uuid4().hex[:6]}",
        "email": "billing@acmecorp.com",
        "phone": "+91 9876543210",
        "billing_address": "Tech Park, Bangalore",
    }
    create_res = client.post("/api/v1/clients", json=client_payload)
    assert create_res.status_code == 201
    client_data = create_res.json()
    client_id = client_data["id"]
    assert client_data["name"] == client_payload["name"]
    assert client_data["is_archived"] is False

    # 2. Duplicate client name returns 409
    dup_res = client.post("/api/v1/clients", json=client_payload)
    assert dup_res.status_code == 409

    # 3. List clients (verify rollups initialized)
    list_res = client.get("/api/v1/clients")
    assert list_res.status_code == 200
    clients_list = list_res.json()
    assert any(c["id"] == client_id for c in clients_list)
    target = next(c for c in clients_list if c["id"] == client_id)
    assert target["total_billed"] == "0.00"
    assert target["outstanding_balance"] == "0.00"

    # 4. Get client detail
    detail_res = client.get(f"/api/v1/clients/{client_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == client_id

    # 5. Update client
    update_res = client.patch(
        f"/api/v1/clients/{client_id}",
        json={"phone": "+91 9999988888"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["phone"] == "+91 9999988888"

    # 6. Soft-archive client (DELETE)
    archive_res = client.delete(f"/api/v1/clients/{client_id}")
    assert archive_res.status_code == 200

    # 7. Default list should exclude archived
    list_active = client.get("/api/v1/clients").json()
    assert not any(c["id"] == client_id for c in list_active)

    # 8. List with include_archived=true should include archived
    list_all = client.get("/api/v1/clients?include_archived=true").json()
    assert any(c["id"] == client_id and c["is_archived"] is True for c in list_all)


def test_project_crud_and_margin_calculation():
    client = get_authenticated_client()

    # Create client first
    c_res = client.post("/api/v1/clients", json={"name": f"Client {uuid.uuid4().hex[:6]}"})
    client_id = c_res.json()["id"]

    # 1. Create project with contract value 150000.00
    p_payload = {
        "client_id": client_id,
        "name": "E-Commerce Web Redesign",
        "description": "Full stack revamp",
        "contract_value": "150000.00",
        "estimated_remaining_costs": "10000.00",
        "currency": "INR",
        "status": "active",
        "start_date": "2026-11-01",
    }
    create_res = client.post("/api/v1/projects", json=p_payload)
    assert create_res.status_code == 201
    proj_data = create_res.json()
    proj_id = proj_data["id"]
    assert proj_data["contract_value"] == "150000.00"

    # 2. Get project detail and check profitability calculations
    detail_res = client.get(f"/api/v1/projects/{proj_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    # Contract: 150000.00, remaining costs: 10000.00 -> Profit: 140000.00 -> Margin: (140000 / 150000) * 100 ≈ 93.33%
    assert detail["contract_value"] == "150000.00"
    assert detail["estimated_total_profit"] == "140000.00"
    assert detail["estimated_profit_margin_percent"] == "93.33"

    # 3. Update project status to completed
    update_res = client.patch(
        f"/api/v1/projects/{proj_id}",
        json={"status": "completed", "estimated_remaining_costs": "0.00"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["status"] == "completed"

    # 4. Zero contract value margin safety (never divide by zero!)
    zero_proj_res = client.post(
        "/api/v1/projects",
        json={
            "client_id": client_id,
            "name": "Pro-bono project",
            "contract_value": "0.00",
            "estimated_remaining_costs": "0.00",
            "currency": "INR",
        },
    )
    assert zero_proj_res.status_code == 201
    zero_detail = client.get(f"/api/v1/projects/{zero_proj_res.json()['id']}").json()
    assert zero_detail["estimated_profit_margin_percent"] is None


def test_tenant_isolation_clients_and_projects():
    user_a_client = get_authenticated_client()
    user_b_client = get_authenticated_client()

    # User A creates a client and project
    client_a_res = user_a_client.post(
        "/api/v1/clients",
        json={"name": f"User A Secret Client {uuid.uuid4().hex[:6]}"},
    )
    client_a_id = client_a_res.json()["id"]

    project_a_res = user_a_client.post(
        "/api/v1/projects",
        json={
            "client_id": client_a_id,
            "name": "User A Secret Project",
            "contract_value": "200000.00",
        },
    )
    project_a_id = project_a_res.json()["id"]

    # User B attempts to access User A's client -> must return 404
    b_get_client = user_b_client.get(f"/api/v1/clients/{client_a_id}")
    assert b_get_client.status_code == 404

    # User B attempts to access User A's project -> must return 404
    b_get_project = user_b_client.get(f"/api/v1/projects/{project_a_id}")
    assert b_get_project.status_code == 404

    # User B attempts to update User A's client -> must return 404
    b_patch_client = user_b_client.patch(
        f"/api/v1/clients/{client_a_id}",
        json={"name": "Hacked Name"},
    )
    assert b_patch_client.status_code == 404

    # User B attempts to create a project linking to User A's client -> must return 404
    b_create_proj = user_b_client.post(
        "/api/v1/projects",
        json={
            "client_id": client_a_id,
            "name": "Intruder Project",
            "contract_value": "50000.00",
        },
    )
    assert b_create_proj.status_code == 404

