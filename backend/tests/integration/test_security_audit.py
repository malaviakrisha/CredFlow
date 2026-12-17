"""Security and Multi-Tenancy Audit Tests.

Audits cross-tenant data isolation and malicious upload protection.
Enforces strict zero-leakage policies across all resource endpoints.
"""

import io
import uuid
from fastapi.testclient import TestClient
from app.main import app


def create_user_session(prefix: str):
    """Register and authenticate a user with an isolated session cookie."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@credflow.dev"
    password = "SecurePassword2026!"

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"{prefix} User",
            "default_currency": "INR",
        },
    )
    assert reg.status_code == 201
    return client, suffix


def test_cross_tenant_data_isolation():
    """Verify that User B cannot read, mutate, reverse, or delete any record created by User A."""
    client_a, suffix_a = create_user_session("user_a")
    client_b, suffix_b = create_user_session("user_b")

    # 1. User A creates client & project
    c_res = client_a.post("/api/v1/clients", json={"name": f"Client A {suffix_a}"})
    assert c_res.status_code == 201
    client_a_id = c_res.json()["id"]

    p_res = client_a.post(
        "/api/v1/projects",
        json={"client_id": client_a_id, "name": f"Project A {suffix_a}", "contract_value": "50000.00"},
    )
    assert p_res.status_code == 201
    project_a_id = p_res.json()["id"]

    # 2. User A creates invoice & payment
    inv_res = client_a.post(
        "/api/v1/invoices",
        json={
            "project_id": project_a_id,
            "invoice_number": f"INV-A-{suffix_a}",
            "issue_date": "2026-10-01",
            "due_date": "2026-10-15",
            "items": [{"description": "Service", "quantity": "1.00", "unit_price": "20000.00"}],
        },
    )
    assert inv_res.status_code == 201
    invoice_a_id = inv_res.json()["id"]

    pay_res = client_a.post(
        "/api/v1/payments",
        json={
            "client_id": client_a_id,
            "amount": "10000.00",
            "payment_date": "2026-10-05",
            "allocations": [{"invoice_id": invoice_a_id, "allocated_amount": "10000.00"}],
        },
    )
    assert pay_res.status_code == 201
    payment_a_id = pay_res.json()["id"]

    # 3. User A creates expense
    exp_res = client_a.post(
        "/api/v1/expenses",
        json={
            "vendor_name": f"Vendor A {suffix_a}",
            "category": "software_license",
            "total_amount": "5000.00",
            "incurred_date": "2026-10-02",
        },
    )
    assert exp_res.status_code == 201
    expense_a_id = exp_res.json()["id"]

    # 4. User A uploads document
    fake_pdf = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\ntrailer\n<<\n/Root 1 0 R\n>>\n%%EOF"
    doc_res = client_a.post(
        "/api/v1/documents/upload",
        files={"file": (f"invoice_a_{suffix_a}.pdf", io.BytesIO(fake_pdf), "application/pdf")},
    )
    assert doc_res.status_code == 201
    document_a_id = doc_res.json()["id"]

    # =========================================================================
    # User B Attempts Unauthorized Access
    # =========================================================================

    # Client access check
    assert client_b.get(f"/api/v1/clients/{client_a_id}").status_code in [403, 404]
    assert client_b.patch(f"/api/v1/clients/{client_a_id}", json={"name": "Hacked"}).status_code in [403, 404]

    # Project access check
    assert client_b.get(f"/api/v1/projects/{project_a_id}").status_code in [403, 404]
    assert client_b.get(f"/api/v1/projects/{project_a_id}/profitability").status_code in [403, 404]

    # Invoice access check
    assert client_b.get(f"/api/v1/invoices/{invoice_a_id}").status_code in [403, 404]
    assert client_b.patch(f"/api/v1/invoices/{invoice_a_id}", json={"status": "cancelled"}).status_code in [403, 404]

    # Payment reversal unauthorized check
    assert client_b.get(f"/api/v1/payments/{payment_a_id}").status_code in [403, 404]
    assert client_b.post(f"/api/v1/payments/{payment_a_id}/reverse").status_code in [403, 404]

    # Expense access check
    assert client_b.get(f"/api/v1/expenses/{expense_a_id}").status_code in [403, 404]
    assert client_b.post(
        f"/api/v1/expenses/{expense_a_id}/payments",
        json={"amount": "1000.00", "paid_date": "2026-10-03"},
    ).status_code in [403, 404]

    # Document access check
    assert client_b.get(f"/api/v1/documents/{document_a_id}").status_code in [403, 404]
    assert client_b.post(
        f"/api/v1/documents/{document_a_id}/confirm",
        json={"target_type": "expense", "total_amount": "500.00", "currency": "INR", "issue_date": "2026-10-01", "vendor_name": "Hack"},
    ).status_code in [403, 404]
    assert client_b.delete(f"/api/v1/documents/{document_a_id}").status_code in [403, 404]


def test_malicious_upload_rejections():
    """Verify upload endpoint rejects disallowed extensions, fake MIME types, and oversized files."""
    client, _ = create_user_session("uploader")

    # 1. Disallowed file extension (.exe)
    res_exe = client.post(
        "/api/v1/documents/upload",
        files={"file": ("malware.exe", io.BytesIO(b"MZ\x90\x00\x03\x00\x00\x00"), "application/octet-stream")},
    )
    assert res_exe.status_code == 400
    assert "not permitted" in res_exe.json()["detail"].lower() or "disallowed" in res_exe.json()["detail"].lower()

    # 2. Fake MIME type (file claims to be PDF but magic bytes are text/script)
    fake_mime_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("payload.pdf", io.BytesIO(b"<?php echo 'pwned'; ?>"), "application/pdf")},
    )
    assert fake_mime_res.status_code == 400
    assert "signature" in fake_mime_res.json()["detail"].lower() or "disallowed" in fake_mime_res.json()["detail"].lower()

    # 3. Oversized file (> 10MB)
    # 10MB + 1KB
    oversized_bytes = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 + 1024)
    res_oversized = client.post(
        "/api/v1/documents/upload",
        files={"file": ("huge.pdf", io.BytesIO(oversized_bytes), "application/pdf")},
    )
    assert res_oversized.status_code in [400, 413]
    assert "exceeds" in res_oversized.json()["detail"].lower() or "maximum" in res_oversized.json()["detail"].lower()
