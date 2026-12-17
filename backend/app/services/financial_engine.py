"""Pure Python Financial Calculation Engine enforcing strict Decimal precision and zero-LLM math."""

from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
from uuid import UUID
from sqlalchemy import and_, func, select
from app.services.ledger import LedgerTotals, workspace_ledger
from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.expense import Expense, ExpenseAllocation, ExpensePayment, ExpenseStatus
from app.models.invoice import Invoice, InvoiceStatus
from app.models.payment import Payment, PaymentAllocation
from app.models.project import Project, ProjectStatus
from app.models.user import User
from app.schemas.analytics import (
    CashFlowSummary,
    DashboardOverview,
    ProjectProfitabilityBreakdown,
)
from app.services.project_service import ProjectService


class FinancialEngine:
    """Deterministic mathematical engine for financial calculations and dashboard aggregations."""

    @staticmethod
    def round_currency(val: Decimal) -> Decimal:
        """Round monetary amount to 2 decimal places using ROUND_HALF_UP."""
        return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @staticmethod
    def calculate_outstanding_receivables(
        invoiced_amount: Decimal,
        received_amount: Decimal,
    ) -> Decimal:
        """Calculate outstanding receivables from invoices and received allocations.

        Invariants: Outstanding receivables cannot be negative.
        """
        diff = invoiced_amount - received_amount
        if diff < Decimal("0.00"):
            return Decimal("0.00")
        return FinancialEngine.round_currency(diff)

    @staticmethod
    def calculate_net_cash_flow(
        payments_received: Decimal,
        costs_paid: Decimal,
    ) -> Decimal:
        """Calculate net cash flow = Cash Received - Costs Paid (Cash Basis)."""
        return FinancialEngine.round_currency(payments_received - costs_paid)

    @staticmethod
    def calculate_estimated_profit(
        contract_value: Decimal,
        costs_incurred: Decimal,
        estimated_remaining_costs: Decimal,
    ) -> Decimal:
        """Calculate estimated total profit = Contract Value - (Costs Incurred + Estimated Remaining Costs)."""
        return FinancialEngine.round_currency(
            contract_value - (costs_incurred + estimated_remaining_costs)
        )

    @staticmethod
    def calculate_profit_margin(
        contract_value: Decimal,
        estimated_profit: Decimal,
    ) -> Optional[Decimal]:
        """Calculate profit margin percentage = (Estimated Profit / Contract Value) * 100.

        Rule 3 Guard: If contract_value <= 0, the margin is undefined (None). Never divide by zero.
        """
        if contract_value <= Decimal("0.00"):
            return None
        margin = (estimated_profit / contract_value) * Decimal("100.00")
        return FinancialEngine.round_currency(margin)

    @staticmethod
    def calculate_expense_proportional_paid(
        allocated_amount: Decimal,
        total_expense_amount: Decimal,
        total_expense_paid: Decimal,
    ) -> Decimal:
        """Calculate proportional paid amount for a project's allocated expense share."""
        if total_expense_amount <= Decimal("0.00"):
            return Decimal("0.00")
        proportional = (allocated_amount / total_expense_amount) * total_expense_paid
        return FinancialEngine.round_currency(proportional)

    @staticmethod
    def aggregate_dashboard_overview(db: Session, user_id: UUID) -> DashboardOverview:
        """Reconcile KPIs with the same grouped invoice and expense ledger as details."""
        snap = workspace_ledger(db, user_id)
        totals = snap.totals
        projects = db.execute(
            select(Project, Client.name).join(Client, Project.client_id == Client.id)
            .where(Project.user_id == user_id, Project.status == ProjectStatus.ACTIVE,
                   Project.currency == snap.currency)
            .order_by(Project.created_at.desc())
        ).all()
        breakdowns = []
        for project, name in projects:
            detail = ProjectService.project_detail(project, name, snap.projects.get(project.id, LedgerTotals()))
            breakdowns.append(ProjectProfitabilityBreakdown.model_validate({
                **detail.model_dump(), "project_id": project.id, "project_name": project.name,
            }))
        return DashboardOverview(
            total_cash_received=f"{snap.cash_received:.2f}",
            total_costs_paid=f"{totals.costs_paid:.2f}",
            net_cash_flow=f"{FinancialEngine.calculate_net_cash_flow(snap.cash_received, totals.costs_paid):.2f}",
            total_invoiced=f"{totals.total_invoiced:.2f}",
            outstanding_receivables=f"{totals.outstanding:.2f}",
            disputed_receivables=f"{totals.disputed:.2f}",
            total_costs_incurred=f"{totals.costs_incurred:.2f}",
            active_projects_count=len(projects),
            total_clients_count=db.scalar(select(func.count(Client.id)).where(
                Client.user_id == user_id, Client.is_archived.is_(False))),
            currency=snap.currency,
            foreign_currency_records=snap.foreign_currency_records,
            projects=breakdowns,
        )

    @staticmethod
    def aggregate_cash_flow_summary(db: Session, user_id: UUID) -> CashFlowSummary:
        """Get all-time ledger totals; the monthly API has explicit calendar scope."""
        snap = workspace_ledger(db, user_id)
        return CashFlowSummary(
            total_cash_received=f"{snap.cash_received:.2f}",
            total_costs_paid=f"{snap.totals.costs_paid:.2f}",
            net_cash_flow=f"{FinancialEngine.calculate_net_cash_flow(snap.cash_received, snap.totals.costs_paid):.2f}",
            currency=snap.currency,
        )
