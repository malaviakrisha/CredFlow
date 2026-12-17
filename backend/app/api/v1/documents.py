"""Document upload, OCR processing, and human-in-the-loop confirmation endpoints."""

from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, enforce_ownership
from app.models.document import DocumentStatus
from app.core.supabase_client import SupabaseStorageService
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.document import (
    DocumentConfirmRequest,
    DocumentConfirmResponse,
    DocumentDetailOut,
    DocumentOut,
)
from app.services.document_service import DocumentService

router = APIRouter()


@router.post(
    "/upload",
    response_model=DocumentDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload financial document for OCR extraction",
)
def upload_document(
    file: UploadFile = File(..., description="Document file (PDF, JPEG, PNG, max 10MB)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentDetailOut:
    """Upload PDF or image document, validate magic bytes, compute SHA-256 hash,

    store file securely in Supabase Storage, and extract candidate metadata.
    """
    return DocumentService.upload_document(db, current_user.id, file)


@router.get(
    "",
    response_model=List[DocumentOut],
    status_code=status.HTTP_200_OK,
    summary="List uploaded documents",
)
def list_documents(
    status: Optional[DocumentStatus] = Query(None, description="Filter by document status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[DocumentOut]:
    """Retrieve all documents owned by current user."""
    return DocumentService.list_documents(db, current_user.id, status_filter=status)


@router.get(
    "/{document_id}",
    response_model=DocumentDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Get document details and extracted metadata",
)
def get_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentDetailOut:
    """Fetch document details, OCR extraction candidates, and a 15-minute presigned preview URL."""
    doc = DocumentService.get_document_or_404(db, current_user.id, document_id)
    enforce_ownership(doc.user_id, current_user)
    return DocumentService.get_document_detail(db, current_user.id, document_id)


@router.post(
    "/{document_id}/confirm",
    response_model=DocumentConfirmResponse,
    status_code=status.HTTP_200_OK,
    summary="Human-in-the-loop confirmation of extracted document",
)
def confirm_document(
    document_id: UUID,
    data: DocumentConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentConfirmResponse:
    """Confirm extracted fields after human review, atomically converting the candidate metadata

    into an authoritative Invoice or Expense.
    """
    doc = DocumentService.get_document_or_404(db, current_user.id, document_id)
    enforce_ownership(doc.user_id, current_user)
    return DocumentService.confirm_document(db, current_user.id, document_id, data)


@router.delete(
    "/{document_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Reject or soft-delete a document",
)
def reject_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """Mark a document as rejected."""
    doc = DocumentService.get_document_or_404(db, current_user.id, document_id)
    enforce_ownership(doc.user_id, current_user)
    DocumentService.reject_document(db, current_user.id, document_id)
    return MessageResponse(message="Document successfully rejected.")


@router.get("/{document_id}/preview", summary="Preview an owned development document")
def preview_document_fallback(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Development-only fallback; never accepts a local filename from the request."""
    if not SupabaseStorageService.local_storage_allowed():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document preview not found.")
    document = DocumentService.get_document_or_404(db, current_user.id, document_id)
    if not DocumentService.owned_storage_key(document):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document preview not found.")
    path = SupabaseStorageService.local_path(document.storage_path)
    if path is None or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document preview not found.")
    return FileResponse(
        path, media_type=document.mime_type, content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{document_id}/retry", response_model=DocumentDetailOut, summary="Retry OCR on an owned document")
def retry_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentDetailOut:
    return DocumentService.retry_document(db, current_user.id, document_id)
