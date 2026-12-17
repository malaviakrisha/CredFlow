"""Pydantic schemas for Payments and Payment Allocations."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, field_validator


class PaymentAllocationCreate(BaseModel):
    invoice_id: UUID
    allocated_amount: Decimal = Field(..., gt=Decimal("0.00"), max_digits=14, decimal_places=2, description="Allocated amount must be positive")


class PaymentAllocationOut(BaseModel):
    id: UUID
    payment_id: UUID
    invoice_id: UUID
    invoice_number: Optional[str] = None
    allocated_amount: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaymentCreate(BaseModel):
    client_id: Optional[UUID] = None
    amount: Decimal = Field(..., gt=Decimal("0.00"), max_digits=14, decimal_places=2, description="Payment amount must be greater than zero")
    payment_date: date
    payment_method: Optional[str] = Field(None, max_length=50)
    reference_number: Optional[str] = Field(None, max_length=100)
    currency: Optional[str] = Field(None, pattern=r'^[A-Za-z]{3}$')
    notes: Optional[str] = None
    idempotency_key: Optional[str] = Field(None, max_length=100)
    allocations: List[PaymentAllocationCreate] = Field(
        default_factory=list,
        description="Optional list of invoice allocations",
    )

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().upper() if v else None


class PaymentOut(BaseModel):
    id: UUID
    user_id: UUID
    client_id: UUID
    client_name: Optional[str] = None
    amount: str
    payment_date: date
    payment_method: Optional[str] = None
    reference_number: Optional[str] = None
    currency: str
    notes: Optional[str] = None
    idempotency_key: Optional[str] = None
    is_reversed: bool
    reversed_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaymentDetailOut(PaymentOut):
    allocations: List[PaymentAllocationOut] = []
    allocated_total: str = "0.00"
    unallocated_amount: str = "0.00"

