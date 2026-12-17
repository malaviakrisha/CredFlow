"""Document processing service: Upload validation, storage, OCR extraction, and human-in-the-loop confirmation."""

import hashlib
import logging
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import and_, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.supabase_client import StorageUnavailable, SupabaseStorageService
from app.models.document import Document, DocumentExtraction, DocumentStatus
from app.models.expense import ExpenseCategory
from app.schemas.document import (
    DocumentConfirmRequest,
    DocumentConfirmResponse,
    DocumentDetailOut,
    DocumentExtractionOut,
    DocumentOut,
)
from app.schemas.invoice import InvoiceCreate, InvoiceItemCreate
from app.schemas.expense import ExpenseCreate
from app.services.invoice_service import InvoiceService
from app.services.expense_service import ExpenseService
from app.services.ocr_parser import OCRParser


logger = logging.getLogger(__name__)


class DocumentService:
    @staticmethod
    def validate_file_signature(content: bytes, filename: str) -> str:
        """Validate file size and magic bytes against allowed document MIME types."""
        # 1. Size check
        max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            )

        if len(content) < 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty or corrupted.",
            )

        # 2. Extension check
        ext = os.path.splitext(filename)[1].lstrip(".").lower()
        if ext not in settings.allowed_extensions_list:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File extension '{ext}' is not permitted. Allowed extensions: {', '.join(settings.allowed_extensions_list)}.",
            )

        signatures = {
            "pdf": (b"%PDF-", "application/pdf"),
            "jpg": (b"\xFF\xD8\xFF", "image/jpeg"),
            "jpeg": (b"\xFF\xD8\xFF", "image/jpeg"),
            "png": (b"\x89PNG\r\n\x1a\n", "image/png"),
        }
        signature = signatures.get(ext)
        if signature and content.startswith(signature[0]):
            return signature[1]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file signature: the contents do not match the PDF, JPEG, or PNG extension.",
        )

    @staticmethod
    def owned_storage_key(document: Document) -> bool:
        parts = document.storage_path.split("/")
        return (
            len(parts) == 2 and parts[0] == str(document.user_id)
            and parts[1] not in {"", ".", ".."} and "\\" not in parts[1]
        )

    @staticmethod
    def _extract(db: Session, document: Document, content: bytes) -> None:
        try:
            result = OCRParser.parse(content, document.mime_type)
        except Exception:
            result = {
                "extracted_data": {},
                "warnings": ["OCR could not read this document. Retry or enter values manually."],
                "confidence_score": None,
                "parser_version": OCRParser.PARSER_VERSION,
            }
        has_text = bool(result["extracted_data"].get("raw_text_length"))
        document.status = DocumentStatus.NEEDS_REVIEW if has_text else DocumentStatus.FAILED
        db.add(DocumentExtraction(document_id=document.id, **result))

    @staticmethod
    def _preview_url(document: Document) -> Optional[str]:
        if not DocumentService.owned_storage_key(document):
            return None
        local_path = SupabaseStorageService.local_path(document.storage_path)
        if local_path is not None and local_path.is_file():
            return f"{settings.API_V1_STR}/documents/{document.id}/preview"
        return SupabaseStorageService.get_signed_url(document.storage_path, expires_in_seconds=900)

    @staticmethod
    def upload_document(
        db: Session,
        user_id: UUID,
        file: UploadFile,
    ) -> DocumentDetailOut:
        """Upload document, validate signature, check duplicates, store file, and trigger OCR extraction."""
        filename = (file.filename or "uploaded_document").replace("\\", "/").rsplit("/", 1)[-1]
        if len(filename) > 255:
            raise HTTPException(status_code=422, detail="File name is too long.")
        content = file.file.read(settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024 + 1)
        detected_mime = DocumentService.validate_file_signature(content, filename)
        sha256 = hashlib.sha256(content).hexdigest()

        # Serialize the same user's repeated upload without touching other users' rows.
        if db.get_bind().dialect.name == "postgresql":
            key = int.from_bytes(hashlib.sha256(user_id.bytes + bytes.fromhex(sha256)).digest()[:8],
                                 "big", signed=True)
            db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
        existing = db.execute(
            select(Document).where(
                Document.user_id == user_id, Document.sha256_hash == sha256,
                Document.status != DocumentStatus.REJECTED,
            ).order_by(Document.created_at.desc())
        ).scalars().first()
        if existing:
            # The same file can be opened or retried without creating a new row.
            return DocumentService.get_document_detail(db, user_id, existing.id)

        doc_id = uuid.uuid4()
        try:
            storage_path = SupabaseStorageService.upload_file(
                user_id=user_id, document_id=doc_id, filename=filename,
                content=content, content_type=detected_mime,
            )
        except StorageUnavailable:
            raise HTTPException(status_code=503, detail="Document storage is temporarily unavailable.") from None

        try:
            document = Document(
                id=doc_id, user_id=user_id, storage_path=storage_path,
                original_filename=filename, file_size_bytes=len(content),
                mime_type=detected_mime, sha256_hash=sha256, status=DocumentStatus.UPLOADED,
            )
            db.add(document)
            db.flush()
            DocumentService._extract(db, document, content)
            db.commit()
        except Exception:
            db.rollback()
            try:
                SupabaseStorageService.delete_new_upload(storage_path)
            except Exception:
                logger.warning("Could not clean up a new document after a database failure.")
            raise
        return DocumentService.get_document_detail(db, user_id, doc_id)

    @staticmethod
    def retry_document(db: Session, user_id: UUID, document_id: UUID) -> DocumentDetailOut:
        document = DocumentService.get_document_or_404(db, user_id, document_id, lock=True)
        if document.status != DocumentStatus.FAILED:
            raise HTTPException(status_code=409, detail="Only a failed extraction can be retried.")
        if not DocumentService.owned_storage_key(document):
            raise HTTPException(status_code=404, detail="Document not found.")
        try:
            content = SupabaseStorageService.read_file(document.storage_path)
        except StorageUnavailable:
            raise HTTPException(status_code=503, detail="Document storage is temporarily unavailable.") from None
        DocumentService.validate_file_signature(content, document.original_filename)
        DocumentService._extract(db, document, content)
        db.commit()
        return DocumentService.get_document_detail(db, user_id, document_id)

    @staticmethod
    def get_document_or_404(db: Session, user_id: UUID, document_id: UUID, *, lock: bool = False) -> Document:
        """Fetch document by ID verifying tenant ownership."""
        query = select(Document).where(and_(Document.id == document_id, Document.user_id == user_id))
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        document = db.execute(query).scalar_one_or_none()
        if not document:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return document

    @staticmethod
    def get_document_detail(
        db: Session,
        user_id: UUID,
        document_id: UUID,
    ) -> DocumentDetailOut:
        """Fetch document detail with extractions and a 15-minute presigned preview URL."""
        document = DocumentService.get_document_or_404(db, user_id, document_id)

        extractions = db.execute(
            select(DocumentExtraction)
            .where(DocumentExtraction.document_id == document.id)
            .order_by(DocumentExtraction.created_at.desc())
        ).scalars().all()

        extractions_out: List[DocumentExtractionOut] = []
        for e in extractions:
            extractions_out.append(
                DocumentExtractionOut(
                    id=e.id,
                    document_id=e.document_id,
                    extracted_data=e.extracted_data,
                    warnings=e.warnings,
                    confidence_score=f"{e.confidence_score:.2f}" if e.confidence_score is not None else None,
                    parser_version=e.parser_version,
                    confirmed_target_type=e.confirmed_target_type,
                    confirmed_target_id=e.confirmed_target_id,
                    confirmed_at=e.confirmed_at,
                    created_at=e.created_at,
                )
            )

        latest_extraction = extractions_out[0] if extractions_out else None
        preview_url = DocumentService._preview_url(document)

        return DocumentDetailOut(
            id=document.id,
            user_id=document.user_id,
            original_filename=document.original_filename,
            file_size_bytes=document.file_size_bytes,
            mime_type=document.mime_type,
            sha256_hash=document.sha256_hash,
            status=document.status,
            preview_url=preview_url,
            created_at=document.created_at,
            updated_at=document.updated_at,
            extractions=extractions_out,
            latest_extraction=latest_extraction,
        )

    @staticmethod
    def list_documents(
        db: Session,
        user_id: UUID,
        status_filter: Optional[DocumentStatus] = None,
    ) -> List[DocumentOut]:
        """List documents owned by user."""
        stmt = select(Document).where(Document.user_id == user_id)
        if status_filter is not None:
            stmt = stmt.where(Document.status == status_filter)
        stmt = stmt.order_by(Document.created_at.desc())

        docs = db.execute(stmt).scalars().all()
        return [
            DocumentOut(
                id=d.id,
                user_id=d.user_id,
                original_filename=d.original_filename,
                file_size_bytes=d.file_size_bytes,
                mime_type=d.mime_type,
                sha256_hash=d.sha256_hash,
                status=d.status,
                preview_url=None,  # Signed previews are only generated for the owned detail route.
                created_at=d.created_at,
                updated_at=d.updated_at,
            )
            for d in docs
        ]

    @staticmethod
    def confirm_document(
        db: Session,
        user_id: UUID,
        document_id: UUID,
        data: DocumentConfirmRequest,
    ) -> DocumentConfirmResponse:
        """Human-in-the-loop confirmation: converts reviewed fields into an authoritative Invoice or Expense."""
        document = DocumentService.get_document_or_404(db, user_id, document_id, lock=True)
        latest_ext = db.execute(
            select(DocumentExtraction)
            .where(DocumentExtraction.document_id == document.id)
            .order_by(DocumentExtraction.created_at.desc())
        ).scalars().first()
        if document.status == DocumentStatus.CONFIRMED:
            if latest_ext and latest_ext.confirmed_target_id and latest_ext.confirmed_target_type:
                return DocumentConfirmResponse(
                    document_id=document_id, status=DocumentStatus.CONFIRMED,
                    confirmed_target_type=latest_ext.confirmed_target_type,
                    confirmed_target_id=latest_ext.confirmed_target_id,
                    message="This document was already confirmed; no extra record was created.",
                )
            raise HTTPException(status_code=409, detail="This document was already confirmed.")
        if document.status not in {DocumentStatus.NEEDS_REVIEW, DocumentStatus.FAILED}:
            raise HTTPException(status_code=409, detail="This document cannot be confirmed in its current state.")

        try:
            if data.target_type == "invoice":
                if not data.project_id or not data.invoice_number or data.due_date is None:
                    raise HTTPException(status_code=422, detail="Choose a project and enter the invoice number and due date.")
                items = data.items or [
                    InvoiceItemCreate(
                        description="Reviewed invoice total (no separate tax breakout)",
                        quantity=Decimal("1.00"), unit_price=data.total_amount,
                        tax_rate=Decimal("0.00"),
                    )
                ]
                if data.due_date < data.issue_date:
                    raise HTTPException(status_code=422, detail="Due date cannot be before issue date.")
                invoice = InvoiceService.create_invoice(
                    db, user_id,
                    InvoiceCreate(
                        project_id=data.project_id, invoice_number=data.invoice_number,
                        issue_date=data.issue_date, due_date=data.due_date, items=items,
                        currency=data.currency, notes=data.notes,
                    ),
                    commit=False,
                )
                if invoice.total_amount != data.total_amount:
                    raise HTTPException(
                        status_code=422,
                        detail=f"The item total ({invoice.total_amount:.2f}) must equal the reviewed total.",
                    )
                confirmed_target_id = invoice.id
            else:
                if not data.vendor_name:
                    raise HTTPException(status_code=422, detail="Enter a vendor name.")
                expense = ExpenseService.create_expense(
                    db, user_id,
                    ExpenseCreate(
                        vendor_name=data.vendor_name,
                        category=data.category or ExpenseCategory.OTHER,
                        description=data.notes, total_amount=data.total_amount,
                        currency=data.currency, incurred_date=data.issue_date,
                        allocations=data.allocations,
                    ),
                    commit=False,
                )
                confirmed_target_id = expense.id

            if latest_ext is None:
                latest_ext = DocumentExtraction(
                    document_id=document_id, extracted_data={}, warnings=[],
                    parser_version="manual-review",
                )
                db.add(latest_ext)
            latest_ext.confirmed_target_type = data.target_type
            latest_ext.confirmed_target_id = confirmed_target_id
            latest_ext.confirmed_at = datetime.now(timezone.utc)
            document.status = DocumentStatus.CONFIRMED
            db.commit()
        except Exception:
            db.rollback()
            raise

        return DocumentConfirmResponse(
            document_id=document_id, status=DocumentStatus.CONFIRMED,
            confirmed_target_type=data.target_type, confirmed_target_id=confirmed_target_id,
            message=f"Document confirmed and linked to its {data.target_type}.",
        )

    @staticmethod
    def reject_document(db: Session, user_id: UUID, document_id: UUID) -> None:
        """Soft-reject document."""
        document = DocumentService.get_document_or_404(db, user_id, document_id, lock=True)
        if document.status == DocumentStatus.CONFIRMED:
            raise HTTPException(status_code=409, detail="A confirmed document cannot be rejected.")
        document.status = DocumentStatus.REJECTED
        db.commit()

