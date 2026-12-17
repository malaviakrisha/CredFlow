"""Integration tests for Document Upload, Magic Bytes Validation, Duplicate Detection, and Human-in-the-Loop Confirmation."""

import io
import uuid
from datetime import date
import pytest
from fastapi.testclient import TestClient
from app.main import app


def get_authenticated_user_context():
    """Helper that registers a user, creates a client and a project, returning context."""
    client = TestClient(app)
    suffix = uuid.uuid4().hex[:8]
    email = f"freelancer_doc_{suffix}@credflow.dev"
    password = "SecurePassword2026!"

    # 1. Register
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"Document Freelancer {suffix}",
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
            "contract_value": "150000.00",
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


def create_minimal_pdf_bytes(text_content: str = "Invoice INV-999 Total: 50000.00") -> bytes:
    """Generate minimal valid PDF bytes with header and text."""
    pdf_content = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f\n0000000010 00000 n\n0000000053 00000 n\n0000000102 00000 n\n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n178\n%%EOF\n"
    )
    # Append unique marker so hash is distinct across tests
    return pdf_content + f"\n% Comment: {text_content} - {uuid.uuid4().hex}".encode("utf-8")


def test_document_upload_validation_and_duplicate_detection():
    ctx = get_authenticated_user_context()
    client = ctx["client"]

    # 1. Disallowed extension
    bad_ext_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("malicious.exe", b"MZ\x90\x00executable content", "application/octet-stream")},
    )
    assert bad_ext_res.status_code == 400

    # 2. Magic bytes mismatch (declared as .pdf, but contains plain text without %PDF- header)
    spoofed_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("invoice.pdf", b"This is not a PDF file", "application/pdf")},
    )
    assert spoofed_res.status_code == 400
    assert "Invalid file signature" in spoofed_res.json()["detail"]

    # 3. Valid PDF upload
    pdf_bytes = create_minimal_pdf_bytes("Acme Corp INV-2026-101 Total: 35000.00")
    upload_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("valid_invoice.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == 201
    doc = upload_res.json()
    assert doc["original_filename"] == "valid_invoice.pdf"
    assert doc["mime_type"] == "application/pdf"
    assert doc["status"] == "needs_review"
    assert doc["sha256_hash"] is not None
    assert doc["preview_url"] is not None
    assert doc["latest_extraction"] is not None
    doc_id = doc["id"]

    # 4. Duplicate upload detection (same exact bytes)
    dup_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("valid_invoice_copy.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup_res.status_code == 409
    assert "Duplicate document" in dup_res.json()["detail"]

    # 5. List documents
    list_res = client.get("/api/v1/documents")
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) >= 1
    assert any(i["id"] == doc_id for i in items)

    # 6. Reject document
    rej_res = client.delete(f"/api/v1/documents/{doc_id}")
    assert rej_res.status_code == 200
    detail_after_rej = client.get(f"/api/v1/documents/{doc_id}").json()
    assert detail_after_rej["status"] == "rejected"


def test_document_confirmation_to_invoice():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    project_id = ctx["project_id"]
    today = date.today()

    # 1. Upload valid document
    pdf_bytes = create_minimal_pdf_bytes("Client Invoice INV-CONF-001 Total 75000.00")
    up_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("client_invoice.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201
    doc_id = up_res.json()["id"]

    # 2. Confirm as authoritative Invoice
    inv_number = f"INV-CONF-{uuid.uuid4().hex[:6]}"
    confirm_payload = {
        "target_type": "invoice",
        "project_id": project_id,
        "invoice_number": inv_number,
        "issue_date": today.isoformat(),
        "total_amount": "75000.00",
        "currency": "INR",
        "notes": "Confirmed from client_invoice.pdf",
    }
    confirm_res = client.post(f"/api/v1/documents/{doc_id}/confirm", json=confirm_payload)
    assert confirm_res.status_code == 200
    conf_data = confirm_res.json()
    assert conf_data["confirmed_target_type"] == "invoice"
    assert conf_data["status"] == "confirmed"
    created_inv_id = conf_data["confirmed_target_id"]

    # 3. Verify created Invoice in database
    inv_res = client.get(f"/api/v1/invoices/{created_inv_id}")
    assert inv_res.status_code == 200
    inv = inv_res.json()
    assert inv["invoice_number"] == inv_number
    assert inv["total_amount"] == "75000.00"
    assert inv["project_id"] == project_id

    # 4. Attempt to re-confirm already confirmed document must fail
    re_conf = client.post(f"/api/v1/documents/{doc_id}/confirm", json=confirm_payload)
    assert re_conf.status_code == 400


def test_document_confirmation_to_expense():
    ctx = get_authenticated_user_context()
    client = ctx["client"]
    project_id = ctx["project_id"]
    today = date.today()

    # 1. Upload receipt document
    pdf_bytes = create_minimal_pdf_bytes("Subcontractor Receipt Vendor DEV Total 18000.00")
    up_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("contractor_receipt.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201
    doc_id = up_res.json()["id"]

    # 2. Confirm as authoritative Expense with project allocation
    confirm_payload = {
        "target_type": "expense",
        "vendor_name": "DevContractor Pro",
        "category": "subcontractor",
        "issue_date": today.isoformat(),
        "total_amount": "18000.00",
        "currency": "INR",
        "notes": "Reviewed and confirmed via OCR Review Studio",
        "allocations": [{"project_id": project_id, "allocated_amount": "18000.00"}],
    }
    confirm_res = client.post(f"/api/v1/documents/{doc_id}/confirm", json=confirm_payload)
    assert confirm_res.status_code == 200
    conf_data = confirm_res.json()
    assert conf_data["confirmed_target_type"] == "expense"
    assert conf_data["status"] == "confirmed"
    created_exp_id = conf_data["confirmed_target_id"]

    # 3. Verify created Expense in database
    exp_res = client.get(f"/api/v1/expenses/{created_exp_id}")
    assert exp_res.status_code == 200
    exp = exp_res.json()
    assert exp["vendor_name"] == "DevContractor Pro"
    assert exp["category"] == "subcontractor"
    assert exp["total_amount"] == "18000.00"
    assert exp["allocated_total"] == "18000.00"

    # 4. Verify Project costs_incurred reflects the confirmed expense
    proj_res = client.get(f"/api/v1/projects/{project_id}")
    assert proj_res.status_code == 200
    assert proj_res.json()["costs_incurred"] == "18000.00"

