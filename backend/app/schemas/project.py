"""Pydantic schemas for Project management."""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, field_validator
from app.models.project import ProjectStatus


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    contract_value: Decimal = Field(Decimal("0.00"), ge=Decimal("0.00"), description="Agreed contract value")
    estimated_remaining_costs: Decimal = Field(Decimal("0.00"), ge=Decimal("0.00"), description="Estimated further costs")
    currency: str = Field("INR", min_length=3, max_length=3)
    status: ProjectStatus = ProjectStatus.ACTIVE
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: str) -> str:
        return v.strip().upper()


class ProjectCreate(ProjectBase):
    client_id: UUID


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    contract_value: Optional[Decimal] = Field(None, ge=Decimal("0.00"))
    estimated_remaining_costs: Optional[Decimal] = Field(None, ge=Decimal("0.00"))
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    status: Optional[ProjectStatus] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().upper() if v else None


class ProjectOut(BaseModel):
    id: UUID
    user_id: UUID
    client_id: UUID
    client_name: Optional[str] = None
    name: str
    description: Optional[str] = None
    contract_value: str
    estimated_remaining_costs: str
    currency: str
    status: ProjectStatus
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectDetailOut(ProjectOut):
    total_invoiced: str = "0.00"
    total_received: str = "0.00"
    costs_incurred: str = "0.00"
    costs_paid: str = "0.00"
    outstanding_invoices: str = "0.00"
    net_cash_flow: str = "0.00"
    estimated_total_profit: str = "0.00"
    estimated_profit_margin_percent: Optional[str] = None

