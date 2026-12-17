"""Pydantic schemas for Invoices and Invoice Items."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from app.models.invoice import InvoiceStatus


class InvoiceItemCreate(BaseModel):
    description: str = Field(..., min_length=1, description="Description of service or deliverable")
    quantity: Decimal = Field(Decimal("1.00"), gt=Decimal("0.00"), max_digits=10, decimal_places=2, description="Quantity must be greater than 0")
    unit_price: Decimal = Field(..., ge=Decimal("0.00"), max_digits=14, decimal_places=2, description="Unit price per item")
    tax_rate: Decimal = Field(Decimal("0.00"), ge=Decimal("0.00"), max_digits=5, decimal_places=2, description="Tax rate percentage (e.g. 18.00)")


class InvoiceItemOut(BaseModel):
    id: UUID
    invoice_id: UUID
    description: str
    quantity: str
    unit_price: str
    tax_rate: str
    total_amount: str

    model_config = ConfigDict(from_attributes=True)


class InvoiceCreate(BaseModel):
    project_id: UUID
    invoice_number: str = Field(..., min_length=1, max_length=100)
    issue_date: date
    due_date: date
    items: List[InvoiceItemCreate] = Field(..., min_length=1, description="At least one item required")
    currency: Optional[str] = Field(None, pattern=r'^[A-Za-z]{3}$')
    notes: Optional[str] = None

    @field_validator("invoice_number")
    @classmethod
    def clean_invoice_number(cls, v: str) -> str:
        return v.strip()

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().upper() if v else None

    @model_validator(mode="before")
    @classmethod
    def unify_items(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if ("items" not in data or not data["items"]) and "line_items" in data:
                data["items"] = data["line_items"]
            if "items" in data and isinstance(data["items"], list):
                for item in data["items"]:
                    if isinstance(item, dict) and "tax_rate" not in item:
                        item["tax_rate"] = Decimal("0.00")
        return data

    @model_validator(mode="after")
    def validate_dates(self):
        if self.due_date < self.issue_date:
            raise ValueError("due_date must be on or after issue_date.")
        return self


class InvoiceUpdate(BaseModel):
    due_date: Optional[date] = None
    status: Optional[InvoiceStatus] = None
    notes: Optional[str] = None


class InvoiceAllocationBrief(BaseModel):
    payment_id: UUID
    payment_date: date
    allocated_amount: str

    model_config = ConfigDict(from_attributes=True)


class InvoiceOut(BaseModel):
    id: UUID
    user_id: UUID
    project_id: UUID
    project_name: Optional[str] = None
    client_id: UUID
    client_name: Optional[str] = None
    invoice_number: str
    issue_date: date
    due_date: date
    subtotal: str
    tax_amount: str
    total_amount: str
    status: InvoiceStatus
    derived_status: str  # DRAFT, ISSUED, PARTIALLY_PAID, PAID, OVERDUE, CANCELLED, DISPUTED
    amount_paid: str
    amount_due: str
    currency: str
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvoiceDetailOut(InvoiceOut):
    items: List[InvoiceItemOut] = []
    allocations: List[InvoiceAllocationBrief] = []

