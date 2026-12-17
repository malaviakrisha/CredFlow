"""Pure Python Financial Calculation Engine enforcing strict Decimal precision and zero-LLM math."""

from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
from uuid import UUID
from sqlalchemy import and_, func, select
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
        """Aggregate comprehensive financial dashboard metrics across all user entities."""
        # 1. Fetch user default currency
        user = db.execute(select(User).where(User.id == user_id)).scalar_one()
        currency = user.default_currency or "INR"

        # 2. Total Cash Received (active, non-reversed payments)
        total_cash_received = db.execute(
            select(func.coalesce(func.sum(Payment.amount), Decimal("0.00")))
            .where(
                and_(
                    Payment.user_id == user_id,
                    Payment.is_reversed.is_(False),
                )
            )
        ).scalar_one()

        # 3. Total Costs Paid (payments on non-cancelled expenses)
        total_costs_paid = db.execute(
            select(func.coalesce(func.sum(ExpensePayment.amount), Decimal("0.00")))
            .select_from(ExpensePayment)
            .join(Expense, ExpensePayment.expense_id == Expense.id)
            .where(
                and_(
                    Expense.user_id == user_id,
                    Expense.status != ExpenseStatus.CANCELLED,
                )
            )
        ).scalar_one()

        # 4. Net Cash Flow
        net_cash_flow = FinancialEngine.calculate_net_cash_flow(
            total_cash_received, total_costs_paid
        )

        # 5. Total Invoiced (non-cancelled invoices)
        total_invoiced = db.execute(
            select(func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")))
            .where(
                and_(
                    Invoice.user_id == user_id,
                    Invoice.status != InvoiceStatus.CANCELLED,
                )
            )
        ).scalar_one()

        # 6. Total Allocations on non-cancelled invoices from non-reversed payments
        total_received_on_active_invoices = db.execute(
            select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
            .select_from(PaymentAllocation)
            .join(Invoice, PaymentAllocation.invoice_id == Invoice.id)
            .join(Payment, PaymentAllocation.payment_id == Payment.id)
            .where(
                and_(
                    Invoice.user_id == user_id,
                    Invoice.status != InvoiceStatus.CANCELLED,
                    Payment.is_reversed.is_(False),
                )
            )
        ).scalar_one()

        # 7. Outstanding Receivables
        outstanding_receivables = FinancialEngine.calculate_outstanding_receivables(
            total_invoiced, total_received_on_active_invoices
        )

        # 8. Total Costs Incurred (non-cancelled expenses)
        total_costs_incurred = db.execute(
            select(func.coalesce(func.sum(Expense.total_amount), Decimal("0.00")))
            .where(
                and_(
                    Expense.user_id == user_id,
                    Expense.status != ExpenseStatus.CANCELLED,
                )
            )
        ).scalar_one()

        # 9. Active Projects Count & Total Clients Count
        active_projects_count = db.execute(
            select(func.count(Project.id))
            .where(
                and_(
                    Project.user_id == user_id,
                    Project.status == ProjectStatus.ACTIVE,
                )
            )
        ).scalar_one()

        total_clients_count = db.execute(
            select(func.count(Client.id))
            .where(
                and_(
                    Client.user_id == user_id,
                    Client.is_archived.is_(False),
                )
            )
        ).scalar_one()

        # 10. Projects Profitability Breakdown
        projects = db.execute(
            select(Project)
            .where(Project.user_id == user_id)
            .order_by(Project.created_at.desc())
        ).scalars().all()

        breakdowns: List[ProjectProfitabilityBreakdown] = []
        for p in projects:
            p_detail = ProjectService.get_project_detail(db, user_id, p.id)
            breakdowns.append(
                ProjectProfitabilityBreakdown(
                    project_id=p_detail.id,
                    project_name=p_detail.name,
                    client_id=p_detail.client_id,
                    client_name=p_detail.client_name or "",
                    contract_value=p_detail.contract_value,
                    total_invoiced=p_detail.total_invoiced,
                    total_received=p_detail.total_received,
                    costs_incurred=p_detail.costs_incurred,
                    costs_paid=p_detail.costs_paid,
                    outstanding_invoices=p_detail.outstanding_invoices,
                    net_cash_flow=p_detail.net_cash_flow,
                    estimated_total_profit=p_detail.estimated_total_profit,
                    estimated_profit_margin_percent=p_detail.estimated_profit_margin_percent,
                    status=p.status.value,
                )
            )

        return DashboardOverview(
            total_cash_received=f"{total_cash_received:.2f}",
            total_costs_paid=f"{total_costs_paid:.2f}",
            net_cash_flow=f"{net_cash_flow:.2f}",
            total_invoiced=f"{total_invoiced:.2f}",
            outstanding_receivables=f"{outstanding_receivables:.2f}",
            total_costs_incurred=f"{total_costs_incurred:.2f}",
            active_projects_count=active_projects_count,
            total_clients_count=total_clients_count,
            currency=currency,
            projects=breakdowns,
        )

    @staticmethod
    def aggregate_cash_flow_summary(db: Session, user_id: UUID) -> CashFlowSummary:
        """Aggregate high-level cash received, costs paid, and net cash flow."""
        user = db.execute(select(User).where(User.id == user_id)).scalar_one()
        currency = user.default_currency or "INR"

        total_cash_received = db.execute(
            select(func.coalesce(func.sum(Payment.amount), Decimal("0.00")))
            .where(
                and_(
                    Payment.user_id == user_id,
                    Payment.is_reversed.is_(False),
                )
            )
        ).scalar_one()

        total_costs_paid = db.execute(
            select(func.coalesce(func.sum(ExpensePayment.amount), Decimal("0.00")))
            .select_from(ExpensePayment)
            .join(Expense, ExpensePayment.expense_id == Expense.id)
            .where(
                and_(
                    Expense.user_id == user_id,
                    Expense.status != ExpenseStatus.CANCELLED,
                )
            )
        ).scalar_one()

        net_cash_flow = FinancialEngine.calculate_net_cash_flow(
            total_cash_received, total_costs_paid
        )

        return CashFlowSummary(
            total_cash_received=f"{total_cash_received:.2f}",
            total_costs_paid=f"{total_costs_paid:.2f}",
            net_cash_flow=f"{net_cash_flow:.2f}",
            currency=currency,
        )

