"""Financial analytics, forecasting, and insights endpoints."""

from typing import Optional
from datetime import date
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.analytics import CashFlowSummary, DashboardOverview
from app.schemas.forecast import FinancialInsightsResponse, ForecastResponse
from app.services.financial_engine import FinancialEngine
from app.services.forecast_service import ForecastService

router = APIRouter()


@router.get(
    "/overview",
    response_model=DashboardOverview,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated financial overview and project profitability",
)
def get_dashboard_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardOverview:
    """Retrieve comprehensive financial health overview: Cash Received, Costs Paid, Net Cash Flow,

    Outstanding Receivables, and individual project profitability breakdowns.
    """
    return FinancialEngine.aggregate_dashboard_overview(db, current_user.id)


@router.get(
    "/cash-flow",
    response_model=CashFlowSummary,
    status_code=status.HTTP_200_OK,
    summary="Get high-level cash flow metrics",
)
def get_cash_flow_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CashFlowSummary:
    """Retrieve total cash received, total costs paid, and net cash flow."""
    return FinancialEngine.aggregate_cash_flow_summary(db, current_user.id)


@router.get(
    "/forecast",
    response_model=ForecastResponse,
    status_code=status.HTTP_200_OK,
    summary="Get trailing 3-month moving average receipts forecast",
)
def get_baseline_forecast(
    reference_date: Optional[date] = Query(None, description="Optional calculation anchor date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ForecastResponse:
    """Compute deterministic trailing 3-month moving average baseline for next-month receipts.

    Handles cold-start: returns has_sufficient_data=False when fewer than 3 distinct months of payment receipts exist.
    """
    return ForecastService.generate_baseline_forecast(
        db, current_user.id, reference_date=reference_date
    )


@router.get(
    "/insights",
    response_model=FinancialInsightsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get rule-based financial insights and risk alerts",
)
def get_financial_insights(
    reference_date: Optional[date] = Query(None, description="Optional calculation anchor date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FinancialInsightsResponse:
    """Evaluate deterministic risk rules:

    1. Overdue invoices with outstanding balance.
    2. Client concentration risk (> 60% of total cash receipts).
    3. Low profit margin active projects (< 20%).
    """
    return ForecastService.generate_rule_based_insights(
        db, current_user.id, reference_date=reference_date
    )
