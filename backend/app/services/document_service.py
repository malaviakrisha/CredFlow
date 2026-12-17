"""Document processing service: Upload validation, storage, OCR extraction, and human-in-the-loop confirmation."""

import hashlib
import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.supabase_client import SupabaseStorageService
from app.models.document import Document, DocumentExtraction, DocumentStatus
from app.models.invoice import Invoice
from app.models.expense import Expense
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

        # 3. Magic bytes check
        if content.startswith(b"%PDF-"):
            return "application/pdf"
        elif content.startswith(b"\xFF\xD8\xFF"):
            return "image/jpeg"
        elif content.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file signature: File header magic bytes do not match declared extension or allowed document types (PDF, JPEG, PNG).",
            )

    @staticmethod
    def upload_document(
        db: Session,
        user_id: UUID,
        file: UploadFile,
    ) -> DocumentDetailOut:
        """Upload document, validate signature, check duplicates, store file, and trigger OCR extraction."""
        filename = file.filename or "uploaded_document"
        content = file.file.read()

        # 1. Validate size, extension, and magic bytes
        detected_mime = DocumentService.validate_file_signature(content, filename)

        # 2. Duplicate detection via SHA-256
        sha256 = hashlib.sha256(content).hexdigest()
        existing = db.execute(
            select(Document).where(
                and_(
                    Document.user_id == user_id,
                    Document.sha256_hash == sha256,
                    Document.status != DocumentStatus.REJECTED,
                )
            )
        ).scalar_one_or_none()

        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate document: This exact file has already been uploaded with ID {existing.id}.",
            )

        # 3. Upload to Supabase Storage (with fallback)
        doc_id = uuid.uuid4()
        storage_path = SupabaseStorageService.upload_file(
            user_id=user_id,
            document_id=doc_id,
            filename=filename,
            content=content,
            content_type=detected_mime,
        )

        # 4. Create Document record
        document = Document(
            id=doc_id,
            user_id=user_id,
            storage_path=storage_path,
            original_filename=filename,
            file_size_bytes=len(content),
            mime_type=detected_mime,
            sha256_hash=sha256,
            status=DocumentStatus.NEEDS_REVIEW,
        )
        db.add(document)
        db.flush()

        # 5. Run deterministic OCR & heuristic extraction
        parse_result = OCRParser.parse(content, detected_mime)

        extraction = DocumentExtraction(
            document_id=document.id,
            extracted_data=parse_result["extracted_data"],
            warnings=parse_result["warnings"],
            confidence_score=parse_result["confidence_score"],
            parser_version=parse_result["parser_version"],
        )
        db.add(extraction)
        db.commit()

        return DocumentService.get_document_detail(db, user_id, document.id)

    @staticmethod
    def get_document_or_404(db: Session, user_id: UUID, document_id: UUID) -> Document:
        """Fetch document by ID verifying tenant ownership."""
        document = db.execute(
            select(Document).where(and_(Document.id == document_id, Document.user_id == user_id))
        ).scalar_one_or_none()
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
        preview_url = SupabaseStorageService.get_signed_url(document.storage_path, expires_in_seconds=900)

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
                preview_url=SupabaseStorageService.get_signed_url(d.storage_path, expires_in_seconds=900),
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
        document = DocumentService.get_document_or_404(db, user_id, document_id)

        if document.status == DocumentStatus.CONFIRMED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Document has already been confirmed.",
            )

        confirmed_target_id: UUID

        if data.target_type == "invoice":
            if not data.project_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="project_id is required to confirm document as an invoice.",
                )
            if not data.invoice_number:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="invoice_number is required to confirm document as an invoice.",
                )

            # Construct line items if none provided by reviewer
            items = data.items
            if not items:
                items = [
                    InvoiceItemCreate(
                        description="Professional deliverables per confirmed document",
                        quantity=Decimal("1.00"),
                        unit_price=data.total_amount,
                        tax_rate=Decimal("0.00"),
                    )
                ]

            inv_create = InvoiceCreate(
                project_id=data.project_id,
                invoice_number=data.invoice_number,
                issue_date=data.issue_date,
                due_date=data.due_date or data.issue_date,
                items=items,
                currency=data.currency,
                notes=data.notes,
            )
            invoice = InvoiceService.create_invoice(db, user_id, inv_create)
            confirmed_target_id = invoice.id

        elif data.target_type == "expense":
            if not data.vendor_name:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="vendor_name is required to confirm document as an expense.",
                )

            exp_create = ExpenseCreate(
                vendor_name=data.vendor_name,
                category=data.category,
                description=data.notes,
                total_amount=data.total_amount,
                currency=data.currency,
                incurred_date=data.issue_date,
                allocations=data.allocations,
            )
            expense_detail = ExpenseService.create_expense(db, user_id, exp_create)
            confirmed_target_id = expense_detail.id

        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unsupported target_type '{data.target_type}'. Must be 'invoice' or 'expense'.",
            )

        # Update extraction status & timestamps
        latest_ext = db.execute(
            select(DocumentExtraction)
            .where(DocumentExtraction.document_id == document.id)
            .order_by(DocumentExtraction.created_at.desc())
        ).scalars().first()

        if latest_ext:
            latest_ext.confirmed_target_type = data.target_type
            latest_ext.confirmed_target_id = confirmed_target_id
            latest_ext.confirmed_at = datetime.now(timezone.utc)

        document.status = DocumentStatus.CONFIRMED
        db.commit()

        return DocumentConfirmResponse(
            document_id=document.id,
            status=DocumentStatus.CONFIRMED,
            confirmed_target_type=data.target_type,
            confirmed_target_id=confirmed_target_id,
            message=f"Document successfully confirmed and converted to authoritative {data.target_type}.",
        )

    @staticmethod
    def reject_document(db: Session, user_id: UUID, document_id: UUID) -> None:
        """Soft-reject document."""
        document = DocumentService.get_document_or_404(db, user_id, document_id)
        document.status = DocumentStatus.REJECTED
        db.commit()

