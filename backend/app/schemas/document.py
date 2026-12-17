"""Pydantic schemas for Document Upload, OCR Extraction, and Human-in-the-Loop Confirmation."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from app.models.document import DocumentStatus
from app.models.expense import ExpenseCategory
from app.schemas.invoice import InvoiceItemCreate
from app.schemas.expense import ExpenseAllocationCreate


class DocumentOut(BaseModel):
    id: UUID
    user_id: UUID
    original_filename: str
    file_size_bytes: int
    mime_type: str
    sha256_hash: str
    status: DocumentStatus
    preview_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentExtractionOut(BaseModel):
    id: UUID
    document_id: UUID
    extracted_data: Dict[str, Any]
    warnings: List[str] = []
    confidence_score: Optional[str] = None
    parser_version: str
    confirmed_target_type: Optional[str] = None
    confirmed_target_id: Optional[UUID] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentDetailOut(DocumentOut):
    extractions: List[DocumentExtractionOut] = []
    latest_extraction: Optional[DocumentExtractionOut] = None


class DocumentConfirmRequest(BaseModel):
    target_type: str = Field(..., pattern="^(invoice|expense)$", description="'invoice' or 'expense'")

    # Common fields
    total_amount: Decimal = Field(..., gt=Decimal("0.00"), max_digits=14, decimal_places=2, description="Total amount must be strictly positive")
    currency: str = Field(..., min_length=3, max_length=3)
    issue_date: date = Field(..., description="Issue date or incurred date")
    notes: Optional[str] = None

    # Invoice target specific fields
    project_id: Optional[UUID] = None
    invoice_number: Optional[str] = Field(None, max_length=100)
    due_date: Optional[date] = None
    items: List[InvoiceItemCreate] = Field(default_factory=list)

    # Expense target specific fields
    vendor_name: Optional[str] = Field(None, max_length=150)
    category: Optional[ExpenseCategory] = ExpenseCategory.OTHER
    allocations: List[ExpenseAllocationCreate] = Field(default_factory=list)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: str) -> str:
        code = v.strip().upper()
        if len(code) != 3 or not code.isascii() or not code.isalpha():
            raise ValueError("Choose a three-letter currency code.")
        return code

    @model_validator(mode="after")
    def validate_review(self):
        if self.target_type == "invoice":
            if not self.project_id or not (self.invoice_number or "").strip() or self.due_date is None:
                raise ValueError("Review project, invoice number and due date before confirming.")
            if self.due_date < self.issue_date:
                raise ValueError("Due date cannot be before issue date.")
        else:
            if not (self.vendor_name or "").strip():
                raise ValueError("Review the vendor name before confirming.")
            if sum((split.allocated_amount for split in self.allocations), Decimal("0.00")) > self.total_amount:
                raise ValueError("Project splits cannot exceed the reviewed expense total.")
        return self


class DocumentConfirmResponse(BaseModel):
    document_id: UUID
    status: DocumentStatus
    confirmed_target_type: str
    confirmed_target_id: UUID
    message: str

    model_config = ConfigDict(from_attributes=True)

