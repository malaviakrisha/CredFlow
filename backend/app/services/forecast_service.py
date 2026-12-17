"""Read-only receipts baselines and scoped financial insights."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.invoice import Invoice
from app.models.payment import Payment
from app.models.project import Project, ProjectStatus
from app.schemas.forecast import (
    FinancialInsight,
    FinancialInsightsResponse,
    ForecastResponse,
    MonthlyReceiptHistory,
)
from app.services.cash_history import (
    ZERO,
    monthly_receipts,
    period_key,
    period_start,
    receipt_filters,
)
from app.services.ledger import (
    OPEN_INVOICE_STATUSES,
    active_invoice_allocations,
    money,
    workspace_currency,
    workspace_ledger,
)


class ForecastService:
    """Uses the last three completed months, not the last three nonzero months."""

    @staticmethod
    def get_next_month_period(reference_date: Optional[date] = None) -> str:
        return period_key(period_start(reference_date or date.today(), 1))

    @staticmethod
    def calculate_3_month_moving_average(
        monthly_receipts: list[Decimal],
    ) -> tuple[Decimal, Decimal, Decimal]:
        """Return the mean and indicative population spread (mean ± one σ)."""
        if len(monthly_receipts) != 3:
            raise ValueError(f"Expected exactly 3 monthly values, got {len(monthly_receipts)}")

        mean = sum(monthly_receipts, ZERO) / Decimal(3)
        variance = sum(((value - mean) ** 2 for value in monthly_receipts), ZERO) / Decimal(3)
        deviation = variance.sqrt()
        return money(mean), money(max(ZERO, mean - deviation)), money(mean + deviation)

    @classmethod
    def generate_baseline_forecast(
        cls,
        db: Session,
        user_id: UUID,
        reference_date: Optional[date] = None,
    ) -> ForecastResponse:
        as_of = reference_date or date.today()
        currency = workspace_currency(db, user_id)
        current_month_start = period_start(as_of)
        last_completed = period_start(as_of, -1)
        required_months = [period_start(as_of, offset) for offset in (-3, -2, -1)]

        # The first recorded eligible receipt shows when tracking began.
        # Earlier months are unknown; after that point, a completed month
        # with no receipt represents zero recorded activity in the ledger.
        first_receipt = db.scalar(
            select(func.min(Payment.payment_date)).where(
                *receipt_filters(user_id, currency, as_of),
                Payment.payment_date < current_month_start,
            )
        )
        coverage_start = period_start(first_receipt) if first_receipt else None
        known_months = [
            month for month in required_months
            if coverage_start is not None and month >= coverage_start
        ]
        # Use a bounded query covering the requested window, never future/current receipts.
        receipts = monthly_receipts(
            db, user_id, currency, required_months[0], current_month_start - timedelta(days=1)
        )
        history = [
            MonthlyReceiptHistory(period=period_key(month), amount=f"{money(receipts.get(month, ZERO)):.2f}")
            for month in known_months
        ]
        target = cls.get_next_month_period(as_of)
        enough = len(known_months) == 3
        response = ForecastResponse(
            target_period=target,
            as_of_date=as_of,
            coverage_start_period=period_key(coverage_start) if coverage_start else None,
            required_periods=[period_key(month) for month in required_months],
            history_months_used=len(known_months),
            has_sufficient_data=enough,
            message=(
                f"Forecast for {target} from the three completed months through "
                f"{period_key(last_completed)}. The current month is excluded."
                if enough else
                f"Insufficient historical data: {len(known_months)} of 3 completed months are covered. "
                "Coverage starts in the first month with a valid recorded receipt."
            ),
            currency=currency,
            monthly_history=history,
        )
        if enough:
            predicted, low, high = cls.calculate_3_month_moving_average(
                [receipts.get(month, ZERO) for month in known_months]
            )
            response.predicted_receipts = f"{predicted:.2f}"
            response.variability_low = f"{low:.2f}"
            response.variability_high = f"{high:.2f}"
        return response

    @classmethod
    def generate_rule_based_insights(
        cls,
        db: Session,
        user_id: UUID,
        reference_date: Optional[date] = None,
    ) -> FinancialInsightsResponse:
        as_of = reference_date or date.today()
        currency = workspace_currency(db, user_id)
        insights: list[FinancialInsight] = []

        paid_by_invoice = active_invoice_allocations(user_id, as_of)
        overdue_rows = db.execute(
            select(Invoice, func.coalesce(paid_by_invoice.c.amount, ZERO))
            .outerjoin(paid_by_invoice, paid_by_invoice.c.invoice_id == Invoice.id)
            .where(
                Invoice.user_id == user_id,
                Invoice.currency == currency,
                Invoice.status.in_(OPEN_INVOICE_STATUSES),
                Invoice.issue_date <= as_of,
                Invoice.due_date < as_of,
            )
            .order_by(Invoice.due_date, Invoice.id)
        )
        for invoice, paid in overdue_rows:
            outstanding = money(max(ZERO, invoice.total_amount - paid))
            if outstanding == ZERO:
                continue
            days = (as_of - invoice.due_date).days
            insights.append(
                FinancialInsight(
                    id=f"overdue-inv-{invoice.id}",
                    category="overdue_invoices",
                    severity="critical" if days >= 30 else "warning",
                    title=f"Invoice #{invoice.invoice_number} is {days} days overdue",
                    message=(
                        f"{currency} {outstanding:.2f} remains due on the invoice "
                        f"originally due {invoice.due_date.isoformat()}."
                    ),
                    metric_value=f"{days} days",
                    action_suggestion="Follow up with the client or verify the payment allocations.",
                    entity_id=invoice.id,
                    entity_type="invoice",
                )
            )

        clients_and_cash = db.execute(
            select(Payment.client_id, Client.name, func.sum(Payment.amount))
            .join(Client, Client.id == Payment.client_id)
            .where(Client.user_id == user_id, *receipt_filters(user_id, currency, as_of))
            .group_by(Payment.client_id, Client.name)
            .order_by(func.sum(Payment.amount).desc(), Payment.client_id)
        ).all()
        total_cash = sum((amount for _, _, amount in clients_and_cash), ZERO)
        for client_id, client_name, cash in clients_and_cash:
            # Compare before display rounding; exactly 60% is not an alert.
            if total_cash <= ZERO or cash <= total_cash * Decimal("0.60"):
                continue
            percent = money(cash * Decimal(100) / total_cash)
            percent_label = "just over 60%" if percent == Decimal("60.00") else f"{percent:.2f}%"
            insights.append(
                FinancialInsight(
                    id=f"concentration-client-{client_id}",
                    category="client_concentration",
                    severity="critical" if cash > total_cash * Decimal("0.80") else "warning",
                    title=f"High client concentration: {client_name}",
                    message=(
                        f"{client_name} represents {percent_label} ({currency} {cash:.2f}) "
                        f"of {currency} {total_cash:.2f} recorded receipts through {as_of.isoformat()}, "
                        "including receipts not allocated to an invoice."
                    ),
                    metric_value=percent_label,
                    action_suggestion="Consider diversifying your client roster.",
                    entity_id=client_id,
                    entity_type="client",
                )
            )

        ledger = workspace_ledger(db, user_id, as_of=as_of)
        active_projects = db.scalars(
            select(Project)
            .where(
                Project.user_id == user_id,
                Project.currency == currency,
                Project.status == ProjectStatus.ACTIVE,
                Project.contract_value > ZERO,
            )
            .order_by(Project.id)
        ).all()
        for project in active_projects:
            figures = ledger.projects.get(project.id)
            costs = figures.costs_incurred if figures is not None else ZERO
            estimate = project.contract_value - costs - project.estimated_remaining_costs
            if estimate >= project.contract_value * Decimal("0.20"):
                continue
            percent = money(estimate * Decimal(100) / project.contract_value)
            percent_label = (
                "just under 20%" if percent == Decimal("20.00")
                else "just below 0%" if estimate < ZERO and percent == ZERO
                else f"{percent:.2f}%"
            )
            insights.append(
                FinancialInsight(
                    id=f"low-margin-proj-{project.id}",
                    category="low_profit_margin",
                    severity="critical" if estimate < ZERO else "warning",
                    title=f"Low estimated margin: {project.name}",
                    message=(
                        f"The estimated margin is {percent_label} from contract value "
                        "minus recorded and remaining estimated project costs."
                    ),
                    metric_value=percent_label,
                    action_suggestion="Review the project’s remaining costs and scope.",
                    entity_id=project.id,
                    entity_type="project",
                )
            )

        return FinancialInsightsResponse(
            insights=insights,
            total_insights=len(insights),
            critical_count=sum(insight.severity == "critical" for insight in insights),
            warning_count=sum(insight.severity == "warning" for insight in insights),
            currency=currency,
            as_of_date=as_of,
        )
