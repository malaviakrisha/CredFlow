"""Pydantic schemas for Client management."""

from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator


class ClientBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=50)
    billing_address: Optional[str] = None

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v


    @field_validator("email", "phone", "billing_address", mode="before")
    @classmethod
    def clean_contact(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=50)
    billing_address: Optional[str] = None
    is_archived: Optional[bool] = None

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, v: Optional[str]) -> Optional[str]:
        return v.strip() if isinstance(v, str) else v


    @field_validator("email", "phone", "billing_address", mode="before")
    @classmethod
    def clean_contact(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

class ClientOut(ClientBase):
    id: UUID
    user_id: UUID
    is_archived: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ClientListItem(ClientOut):
    total_billed: str = "0.00"
    total_received: str = "0.00"
    outstanding_balance: str = "0.00"
    disputed_balance: str = "0.00"
    currency: str = "INR"
    active_projects_count: int = 0


class ClientDetailOut(ClientOut):
    total_billed: str = "0.00"
    total_received: str = "0.00"
    outstanding_balance: str = "0.00"
    disputed_balance: str = "0.00"
    currency: str = "INR"
    projects: List["ProjectBrief"] = []


class ProjectBrief(BaseModel):
    id: UUID
    name: str
    contract_value: str
    currency: str
    status: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

