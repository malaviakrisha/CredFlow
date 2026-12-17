"""Baseline Forecasting and Rule-Based Financial Insights Service.

Implements pure Python 3-month moving average forecasting (zero-LLM math)
and rule-based financial risk heuristics (overdue invoices, client concentration, low margins).
"""

import math
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple
from uuid import UUID, uuid4
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.forecast import Forecast
from app.models.invoice import Invoice, InvoiceStatus
from app.models.payment import Payment, PaymentAllocation
from app.models.project import Project, ProjectStatus
from app.models.user import User
from app.schemas.forecast import (
    FinancialInsight,
    FinancialInsightsResponse,
    ForecastResponse,
    MonthlyReceiptHistory,
)
from app.services.financial_engine import FinancialEngine
from app.services.project_service import ProjectService


class ForecastService:
    """Service providing baseline statistical forecasting and rule-based financial insights."""

    @staticmethod
    def get_next_month_period(reference_date: Optional[date] = None) -> str:
        """Calculate the next calendar month string 'YYYY-MM'."""
        ref = reference_date or date.today()
        if ref.month == 12:
            return f"{ref.year + 1}-01"
        return f"{ref.year}-{ref.month + 1:02d}"

    @staticmethod
    def calculate_3_month_moving_average(
        monthly_receipts: List[Decimal],
    ) -> Tuple[Decimal, Decimal, Decimal]:
        """Compute the moving average and standard deviation bounds of 3 values.

        Strictly uses Decimal arithmetic with ROUND_HALF_UP.
        Returns: (predicted_average, confidence_low, confidence_high)
        """
        if len(monthly_receipts) != 3:
            raise ValueError(f"Expected exactly 3 monthly values, got {len(monthly_receipts)}")

        # Mean = (M1 + M2 + M3) / 3
        total = sum(monthly_receipts, Decimal("0.00"))
        predicted = (total / Decimal("3")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Sample Variance & Standard Deviation
        diff_sq_sum = sum(
            ((m - predicted) ** 2 for m in monthly_receipts),
            Decimal("0.00"),
        )
        variance = diff_sq_sum / Decimal("3")
        # Decimal square root via math.sqrt converted from string Decimal representation
        std_dev = Decimal(str(round(math.sqrt(float(variance)), 2))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        conf_low = max(Decimal("0.00"), predicted - std_dev)
        conf_high = predicted + std_dev

        return (
            FinancialEngine.round_currency(predicted),
            FinancialEngine.round_currency(conf_low),
            FinancialEngine.round_currency(conf_high),
        )

    @classmethod
    def generate_baseline_forecast(
        cls,
        db: Session,
        user_id: UUID,
        reference_date: Optional[date] = None,
    ) -> ForecastResponse:
        """Generate 3-month moving average baseline receipts forecast for the next period.

        Handles cold-start: if fewer than 3 months of history exist, returns has_sufficient_data=False.
        """
        ref_date = reference_date or date.today()
        user = db.execute(select(User).where(User.id == user_id)).scalar_one()
        currency = user.default_currency or "INR"

        # 1. Fetch all non-reversed payments owned by the user
        payments = db.execute(
            select(Payment)
            .where(
                and_(
                    Payment.user_id == user_id,
                    Payment.is_reversed.is_(False),
                )
            )
            .order_by(Payment.payment_date.asc())
        ).scalars().all()

        # 2. Aggregate receipts by month ('YYYY-MM')
        monthly_map: Dict[str, Decimal] = {}
        for p in payments:
            period_str = p.payment_date.strftime("%Y-%m")
            monthly_map[period_str] = monthly_map.get(period_str, Decimal("0.00")) + p.amount

        # Sort distinct historical periods chronologically
        sorted_periods = sorted(monthly_map.keys())
        history_list = [
            MonthlyReceiptHistory(
                period=period,
                amount=f"{monthly_map[period]:.2f}",
            )
            for period in sorted_periods
        ]

        target_period = cls.get_next_month_period(ref_date)
        history_count = len(sorted_periods)

        # 3. Cold Start Check: Need at least 3 distinct calendar months of payment history
        if history_count < 3:
            return ForecastResponse(
                target_period=target_period,
                predicted_receipts=None,
                confidence_interval_low=None,
                confidence_interval_high=None,
                method="moving_average_3",
                history_months_used=history_count,
                has_sufficient_data=False,
                message=(
                    f"Insufficient historical data: {history_count} month(s) found. "
                    "At least 3 distinct months of payment receipts are required for baseline forecasting."
                ),
                currency=currency,
                monthly_history=history_list,
            )

        # 4. Extract trailing 3 months
        trailing_3_periods = sorted_periods[-3:]
        trailing_values = [monthly_map[p] for p in trailing_3_periods]

        predicted, low, high = cls.calculate_3_month_moving_average(trailing_values)

        # 5. Persist or update forecast in database
        existing_forecast = db.execute(
            select(Forecast).where(
                and_(
                    Forecast.user_id == user_id,
                    Forecast.target_period == target_period,
                )
            )
        ).scalar_one_or_none()

        if existing_forecast:
            existing_forecast.predicted_receipts = predicted
            existing_forecast.confidence_interval_low = low
            existing_forecast.confidence_interval_high = high
            existing_forecast.history_months_used = 3
            existing_forecast.method = "moving_average_3"
        else:
            new_forecast = Forecast(
                id=uuid4(),
                user_id=user_id,
                target_period=target_period,
                predicted_receipts=predicted,
                confidence_interval_low=low,
                confidence_interval_high=high,
                method="moving_average_3",
                is_machine_learning=False,
                history_months_used=3,
            )
            db.add(new_forecast)

        db.commit()

        return ForecastResponse(
            target_period=target_period,
            predicted_receipts=f"{predicted:.2f}",
            confidence_interval_low=f"{low:.2f}",
            confidence_interval_high=f"{high:.2f}",
            method="moving_average_3",
            history_months_used=3,
            has_sufficient_data=True,
            message=(
                f"Next month receipts forecast ({target_period}) computed using trailing 3-month "
                f"moving average ({', '.join(trailing_3_periods)})."
            ),
            currency=currency,
            monthly_history=history_list,
        )

    @classmethod
    def generate_rule_based_insights(
        cls,
        db: Session,
        user_id: UUID,
        reference_date: Optional[date] = None,
    ) -> FinancialInsightsResponse:
        """Evaluate deterministic rule-based financial risk heuristics.

        Rules:
        1. Overdue Invoices: Flags invoices past their due date with outstanding balance.
        2. Client Concentration: Flags any client representing > 60% of total cash receipts.
        3. Low Margin Projects: Flags active projects with profit margin < 20%.
        """
        today = reference_date or date.today()
        user = db.execute(select(User).where(User.id == user_id)).scalar_one()
        currency = user.default_currency or "INR"

        insights: List[FinancialInsight] = []

        # ======================================================================
        # Rule 1: Overdue Invoices Heuristic
        # ======================================================================
        overdue_invoices = db.execute(
            select(Invoice)
            .where(
                and_(
                    Invoice.user_id == user_id,
                    Invoice.status != InvoiceStatus.CANCELLED,
                    Invoice.due_date < today,
                )
            )
            .order_by(Invoice.due_date.asc())
        ).scalars().all()

        for inv in overdue_invoices:
            # Calculate actual outstanding balance
            allocated_sum = db.execute(
                select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
                .select_from(PaymentAllocation)
                .join(Payment, PaymentAllocation.payment_id == Payment.id)
                .where(
                    and_(
                        PaymentAllocation.invoice_id == inv.id,
                        Payment.is_reversed.is_(False),
                    )
                )
            ).scalar_one()

            outstanding = FinancialEngine.calculate_outstanding_receivables(
                inv.total_amount, allocated_sum
            )

            if outstanding > Decimal("0.00"):
                days_overdue = (today - inv.due_date).days
                is_critical = days_overdue >= 30
                severity = "critical" if is_critical else "warning"

                insights.append(
                    FinancialInsight(
                        id=f"overdue-inv-{inv.id}",
                        category="overdue_invoices",
                        severity=severity,
                        title=f"Invoice #{inv.invoice_number} is {days_overdue} days overdue",
                        message=(
                            f"Invoice #{inv.invoice_number} has an outstanding balance of "
                            f"{currency} {outstanding:.2f} that was due on {inv.due_date.isoformat()}."
                        ),
                        metric_value=f"{days_overdue} days",
                        action_suggestion="Send a payment reminder or follow up with the client immediately.",
                        entity_id=inv.id,
                        entity_type="invoice",
                    )
                )

        # ======================================================================
        # Rule 2: Client Concentration Risk (> 60% of total revenue)
        # ======================================================================
        total_cash_received = db.execute(
            select(func.coalesce(func.sum(Payment.amount), Decimal("0.00")))
            .where(
                and_(
                    Payment.user_id == user_id,
                    Payment.is_reversed.is_(False),
                )
            )
        ).scalar_one()

        if total_cash_received > Decimal("0.00"):
            clients = db.execute(
                select(Client).where(Client.user_id == user_id)
            ).scalars().all()

            for client in clients:
                # Sum payments allocated to this client's invoices
                client_revenue = db.execute(
                    select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
                    .select_from(PaymentAllocation)
                    .join(Invoice, PaymentAllocation.invoice_id == Invoice.id)
                    .join(Payment, PaymentAllocation.payment_id == Payment.id)
                    .where(
                        and_(
                            Invoice.client_id == client.id,
                            Invoice.status != InvoiceStatus.CANCELLED,
                            Payment.is_reversed.is_(False),
                        )
                    )
                ).scalar_one()

                concentration = client_revenue / total_cash_received
                if concentration > Decimal("0.60"):
                    concentration_pct = FinancialEngine.round_currency(
                        concentration * Decimal("100.00")
                    )
                    is_critical = concentration > Decimal("0.80")
                    severity = "critical" if is_critical else "warning"

                    insights.append(
                        FinancialInsight(
                            id=f"concentration-client-{client.id}",
                            category="client_concentration",
                            severity=severity,
                            title=f"High Client Concentration: {client.name} ({concentration_pct}%)",
                            message=(
                                f"Client '{client.name}' accounts for {concentration_pct}% ({currency} {client_revenue:.2f}) "
                                f"of your total cash receipts ({currency} {total_cash_received:.2f})."
                            ),
                            metric_value=f"{concentration_pct}%",
                            action_suggestion=(
                                "Diversify client roster to mitigate cash-flow vulnerability if this contract terminates."
                            ),
                            entity_id=client.id,
                            entity_type="client",
                        )
                    )

        # ======================================================================
        # Rule 3: Low-Margin Active Projects (< 20% margin)
        # ======================================================================
        active_projects = db.execute(
            select(Project)
            .where(
                and_(
                    Project.user_id == user_id,
                    Project.status == ProjectStatus.ACTIVE,
                )
            )
        ).scalars().all()

        for proj in active_projects:
            p_detail = ProjectService.get_project_detail(db, user_id, proj.id)
            if p_detail.estimated_profit_margin_percent is not None:
                margin_val = Decimal(p_detail.estimated_profit_margin_percent)
                if margin_val < Decimal("20.00"):
                    is_negative = margin_val < Decimal("0.00")
                    severity = "critical" if is_negative else "warning"

                    msg_tail = (
                        "is operating at a loss."
                        if is_negative
                        else "is below the healthy 20% freelance target margin."
                    )

                    insights.append(
                        FinancialInsight(
                            id=f"low-margin-proj-{proj.id}",
                            category="low_profit_margin",
                            severity=severity,
                            title=f"Low Profit Margin: {proj.name} ({margin_val:.1f}%)",
                            message=(
                                f"Project '{proj.name}' has a profit margin of {margin_val:.1f}% and {msg_tail} "
                                f"Contract value is {currency} {p_detail.contract_value} vs. incurred costs {currency} {p_detail.costs_incurred}."
                            ),
                            metric_value=f"{margin_val:.1f}%",
                            action_suggestion=(
                                "Review project scope, renegotiate billable milestones, or optimize contractor/hosting expenses."
                            ),
                            entity_id=proj.id,
                            entity_type="project",
                        )
                    )

        # Count critical & warning
        critical_count = sum(1 for i in insights if i.severity == "critical")
        warning_count = sum(1 for i in insights if i.severity == "warning")

        return FinancialInsightsResponse(
            insights=insights,
            total_insights=len(insights),
            critical_count=critical_count,
            warning_count=warning_count,
            currency=currency,
        )

