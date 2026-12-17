"""Pydantic schemas for Project management."""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from app.models.project import ProjectStatus


def _blank_date(value):
    return None if isinstance(value, str) and not value.strip() else value


def _project_name(value):
    return value.strip() if isinstance(value, str) else value


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    contract_value: Decimal = Field(Decimal("0.00"), ge=Decimal("0.00"), max_digits=14, decimal_places=2, description="Agreed contract value")
    estimated_remaining_costs: Decimal = Field(Decimal("0.00"), ge=Decimal("0.00"), max_digits=14, decimal_places=2, description="Estimated further costs")
    currency: Optional[str] = Field(None, pattern=r"^[A-Za-z]{3}$")
    status: ProjectStatus = ProjectStatus.ACTIVE
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    _dates = field_validator("start_date", "end_date", mode="before")(_blank_date)
    _name = field_validator("name", mode="before")(_project_name)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().upper() if v else None


    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("End date must be on or after the start date.")
        return self


class ProjectCreate(ProjectBase):
    client_id: UUID


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    contract_value: Optional[Decimal] = Field(None, ge=Decimal("0.00"), max_digits=14, decimal_places=2)
    estimated_remaining_costs: Optional[Decimal] = Field(None, ge=Decimal("0.00"), max_digits=14, decimal_places=2)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    status: Optional[ProjectStatus] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    model_config = ConfigDict(extra="forbid")
    _dates = field_validator("start_date", "end_date", mode="before")(_blank_date)
    _name = field_validator("name", mode="before")(_project_name)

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
    disputed_balance: str = "0.00"
    net_cash_flow: str = "0.00"
    estimated_total_profit: str = "0.00"
    estimated_profit_margin_percent: Optional[str] = None

