"""Pydantic schemas for Financial Analytics and Dashboard KPIs."""

from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict


class ProjectProfitabilityBreakdown(BaseModel):
    project_id: UUID
    project_name: str
    client_id: UUID
    client_name: str
    contract_value: str
    total_invoiced: str
    total_received: str
    costs_incurred: str
    costs_paid: str
    outstanding_invoices: str
    net_cash_flow: str
    estimated_total_profit: str
    estimated_profit_margin_percent: Optional[str] = None
    status: str

    model_config = ConfigDict(from_attributes=True)


class DashboardOverview(BaseModel):
    total_cash_received: str
    total_costs_paid: str
    net_cash_flow: str
    total_invoiced: str
    outstanding_receivables: str
    disputed_receivables: str = "0.00"
    foreign_currency_records: int = 0
    total_costs_incurred: str
    active_projects_count: int
    total_clients_count: int
    currency: str
    projects: List[ProjectProfitabilityBreakdown] = []

    model_config = ConfigDict(from_attributes=True)


class CashFlowSummary(BaseModel):
    total_cash_received: str
    total_costs_paid: str
    net_cash_flow: str
    currency: str

    model_config = ConfigDict(from_attributes=True)



class CashFlowMonth(BaseModel):
    period: str  # YYYY-MM
    cash_received: str
    costs_paid: str
    net_flow: str
    is_partial: bool


class CashFlowHistory(CashFlowSummary):
    period_start: date
    as_of_date: date
    entries: List[CashFlowMonth]
