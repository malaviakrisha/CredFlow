"""Pydantic schemas for Expenses, Expense Allocations, and Expense Payments."""

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from pydantic import AliasChoices, BaseModel, Field, ConfigDict, field_validator, model_validator
from app.models.expense import ExpenseCategory, ExpenseStatus


class ExpenseAllocationCreate(BaseModel):
    project_id: UUID
    allocated_amount: Decimal = Field(
        ...,
        gt=Decimal("0.00"), max_digits=14, decimal_places=2,
        description="Allocated amount must be strictly greater than 0",
    )


class ExpenseAllocationOut(BaseModel):
    id: UUID
    expense_id: UUID
    project_id: UUID
    project_name: Optional[str] = None
    allocated_amount: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpenseAllocationUpdate(BaseModel):
    allocations: List[ExpenseAllocationCreate] = Field(
        default_factory=list,
        description="List of project cost allocations",
    )


class ExpensePaymentCreate(BaseModel):
    amount: Decimal = Field(
        ...,
        gt=Decimal("0.00"), max_digits=14, decimal_places=2,
        description="Payment amount must be strictly greater than 0",
    )
    paid_date: date = Field(validation_alias=AliasChoices('paid_date', 'payment_date'))
    idempotency_key: Optional[str] = Field(None, min_length=1, max_length=100)
    payment_method: Optional[str] = Field(None, max_length=50)
    reference_number: Optional[str] = Field(None, max_length=100)


class ExpensePaymentOut(BaseModel):
    id: UUID
    expense_id: UUID
    amount: str
    paid_date: date
    payment_method: Optional[str] = None
    reference_number: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpenseCreate(BaseModel):
    vendor_name: str = Field(..., min_length=1, max_length=150)
    category: ExpenseCategory = ExpenseCategory.OTHER
    description: Optional[str] = None
    total_amount: Decimal = Field(
        ...,
        gt=Decimal("0.00"), max_digits=14, decimal_places=2,
        description="Total expense amount must be strictly greater than 0",
    )
    currency: Optional[str] = Field(None, pattern=r'^[A-Za-z]{3}$')
    incurred_date: date
    allocations: List[ExpenseAllocationCreate] = Field(
        default_factory=list,
        validation_alias=AliasChoices('allocations', 'project_allocations'),
        description="Optional project split allocations",
    )

    @field_validator("vendor_name")
    @classmethod
    def clean_vendor_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("vendor_name cannot be empty.")
        return v

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().upper() if v else None

    @model_validator(mode="after")
    def validate_allocations_sum(self):
        if self.allocations:
            alloc_sum = sum((a.allocated_amount for a in self.allocations), Decimal("0.00"))
            if alloc_sum > self.total_amount:
                raise ValueError(
                    f"Total allocated amount ({alloc_sum}) cannot exceed expense total ({self.total_amount})."
                )
        return self


class ExpenseUpdate(BaseModel):
    vendor_name: Optional[str] = Field(None, min_length=1, max_length=150)
    category: Optional[ExpenseCategory] = None
    description: Optional[str] = None
    incurred_date: Optional[date] = None
    status: Optional[ExpenseStatus] = None

    @field_validator("vendor_name")
    @classmethod
    def clean_vendor_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("vendor_name cannot be empty.")
        return v


class ExpenseOut(BaseModel):
    id: UUID
    user_id: UUID
    vendor_name: str
    category: ExpenseCategory
    description: Optional[str] = None
    total_amount: str
    currency: str
    incurred_date: date
    status: ExpenseStatus
    derived_status: str
    paid_total: str = "0.00"
    amount_remaining: str = "0.00"
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpenseDetailOut(ExpenseOut):
    allocations: List[ExpenseAllocationOut] = []
    payments: List[ExpensePaymentOut] = []
    allocated_total: str = "0.00"
    unallocated_amount: str = "0.00"

