"""Pydantic schemas for Baseline Forecasting and Rule-Based Financial Insights."""

from datetime import date
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class MonthlyReceiptHistory(BaseModel):
    period: str  # 'YYYY-MM'
    amount: str

    model_config = ConfigDict(from_attributes=True)


class ForecastResponse(BaseModel):
    target_period: str  # 'YYYY-MM'
    predicted_receipts: Optional[str] = None
    variability_low: Optional[str] = None
    variability_high: Optional[str] = None
    as_of_date: date
    coverage_start_period: Optional[str] = None
    required_periods: List[str]
    method: str = "moving_average_3"
    history_months_used: int
    has_sufficient_data: bool
    message: str
    currency: str
    monthly_history: List[MonthlyReceiptHistory] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class FinancialInsight(BaseModel):
    id: str
    category: str  # 'overdue_invoices', 'client_concentration', 'low_profit_margin'
    severity: str  # 'info', 'warning', 'critical'
    title: str
    message: str
    metric_value: Optional[str] = None
    action_suggestion: str
    entity_id: Optional[UUID] = None
    entity_type: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class FinancialInsightsResponse(BaseModel):
    insights: List[FinancialInsight] = Field(default_factory=list)
    total_insights: int
    critical_count: int
    warning_count: int
    currency: str

    model_config = ConfigDict(from_attributes=True)
    as_of_date: date
