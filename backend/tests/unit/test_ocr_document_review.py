"""Synthetic checks: no database, cloud client, or real uploaded documents."""

import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.supabase_client import StorageUnavailable, SupabaseStorageService
from app.models.document import DocumentStatus
from app.schemas.document import DocumentConfirmRequest
from app.services.document_service import DocumentService
from app.services.invoice_service import InvoiceService


def invoice_review(**overrides):
    return {
        "target_type": "invoice",
        "project_id": uuid4(),
        "invoice_number": "SYN-2026-01",
        "issue_date": "2026-10-01",
        "due_date": "2026-10-30",
        "total_amount": "118.00",
        "currency": "INR",
        "items": [{"description": "Review", "quantity": "1", "unit_price": "100", "tax_rate": "18"}],
        **overrides,
    }


def test_review_requires_confirmed_currency_and_due_date():
    with pytest.raises(ValidationError):
        DocumentConfirmRequest(**invoice_review(currency=None))
    with pytest.raises(ValidationError):
        DocumentConfirmRequest(**invoice_review(due_date=None))
    with pytest.raises(ValidationError):
        DocumentConfirmRequest(**invoice_review(due_date="2026-09-30"))


def test_confirmation_calls_ledger_without_intermediate_commit_and_rolls_back(monkeypatch):
    user_id = uuid4()
    doc_id = uuid4()
    document = SimpleNamespace(id=doc_id, status=DocumentStatus.NEEDS_REVIEW)
    extraction = SimpleNamespace(confirmed_target_id=None, confirmed_target_type=None)
    db = Mock()
    db.execute.return_value.scalars.return_value.first.return_value = extraction
    get_document = Mock(return_value=document)
    ledger = Mock(return_value=SimpleNamespace(id=uuid4(), total_amount=118))
    monkeypatch.setattr(DocumentService, "get_document_or_404", get_document)
    monkeypatch.setattr(InvoiceService, "create_invoice", ledger)
    db.commit.side_effect = RuntimeError("synthetic commit failure")
    with pytest.raises(RuntimeError, match="synthetic commit failure"):
        DocumentService.confirm_document(db, user_id, doc_id, DocumentConfirmRequest(**invoice_review()))
    get_document.assert_called_once_with(db, user_id, doc_id, lock=True)
    assert ledger.call_args.kwargs["commit"] is False
    db.commit.assert_called_once()
    db.rollback.assert_called_once()


def test_confirm_retry_does_not_create_another_ledger_record(monkeypatch):
    user_id, doc_id, target_id = uuid4(), uuid4(), uuid4()
    document = SimpleNamespace(id=doc_id, status=DocumentStatus.CONFIRMED)
    extraction = SimpleNamespace(confirmed_target_id=target_id, confirmed_target_type="invoice")
    db = Mock()
    db.execute.return_value.scalars.return_value.first.return_value = extraction
    ledger = Mock()
    monkeypatch.setattr(DocumentService, "get_document_or_404", Mock(return_value=document))
    monkeypatch.setattr(InvoiceService, "create_invoice", ledger)
    result = DocumentService.confirm_document(db, user_id, doc_id, DocumentConfirmRequest(**invoice_review()))
    assert result.confirmed_target_id == target_id
    ledger.assert_not_called()
    db.commit.assert_not_called()


def test_upload_reads_only_up_to_configured_limit(monkeypatch):
    from app.services import document_service

    class BoundedStream(io.BytesIO):
        def read(self, size=-1):
            assert size == 1024 * 1024 + 1
            return super().read(size)

    monkeypatch.setattr(document_service.settings, "MAX_UPLOAD_SIZE_MB", 1)
    synthetic = SimpleNamespace(filename="demo.pdf", file=BoundedStream(b"%PDF-" + b"x" * 1024 * 1024))
    db = Mock()
    with pytest.raises(HTTPException) as raised:
        DocumentService.upload_document(db, uuid4(), synthetic)
    assert raised.value.status_code == 413
    db.execute.assert_not_called()


def test_production_disables_local_upload_fallback(monkeypatch, tmp_path):
    from app.core import supabase_client

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(supabase_client.settings, "APP_ENV", "production")
    monkeypatch.setattr(SupabaseStorageService, "get_client", lambda: None)
    with pytest.raises(StorageUnavailable):
        SupabaseStorageService.upload_file(uuid4(), uuid4(), "synthetic.pdf", b"synthetic", "application/pdf")
    assert not Path("uploads/documents").exists()


def test_private_preview_requires_the_same_owner(monkeypatch, tmp_path):
    """Exercise the normal preview endpoint with a fake owner and synthetic bytes."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api import deps
    from app.api.v1.documents import router
    from app.core import supabase_client

    owner_id, other_id, document_id = uuid4(), uuid4(), uuid4()
    root = tmp_path / "private-documents-test"
    file_key = f"{owner_id}/{document_id}.pdf"
    blob_path = root / file_key
    blob_path.parent.mkdir(parents=True)
    blob_path.write_bytes(b"%PDF synthetic owner preview")
    monkeypatch.setattr(supabase_client.settings, "APP_ENV", "test")
    monkeypatch.setattr(supabase_client.settings, "DOCUMENTS_LOCAL_ROOT", str(root))
    fake_document = SimpleNamespace(
        id=document_id, user_id=owner_id, storage_path=file_key, mime_type="application/pdf",
    )
    selected_user = SimpleNamespace(id=owner_id)
    db = Mock()

    def owned_doc(session, requested_user, requested_doc):
        assert session is db and requested_doc == document_id
        if requested_user != owner_id:
            raise HTTPException(status_code=404, detail="Document not found.")
        return fake_document

    monkeypatch.setattr(DocumentService, "get_document_or_404", owned_doc)
    app = FastAPI()
    app.include_router(router, prefix="/documents")
    app.dependency_overrides[deps.get_current_user] = lambda: selected_user
    app.dependency_overrides[deps.get_db] = lambda: db
    client = TestClient(app)
    path = f"/documents/{document_id}/preview"
    response = client.get(path)
    assert response.status_code == 200
    assert response.content == b"%PDF synthetic owner preview"
    assert response.headers["cache-control"] == "private, no-store"
    selected_user.id = other_id
    assert client.get(path).status_code == 404
    selected_user.id = owner_id
    monkeypatch.setattr(supabase_client.settings, "APP_ENV", "production")
    assert client.get(path).status_code == 404
