"""Project management service enforcing client association, status flows, and profitability calculations."""

from uuid import UUID
from typing import List, Optional
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy.orm import Session
from sqlalchemy import select, func, and_
from fastapi import HTTPException, status

from app.models.project import Project, ProjectStatus
from app.models.client import Client
from app.models.invoice import Invoice, InvoiceStatus
from app.models.payment import PaymentAllocation
from app.models.expense import Expense, ExpenseAllocation, ExpensePayment
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectOut, ProjectDetailOut
from app.services.client_service import ClientService


class ProjectService:
    @staticmethod
    def create_project(db: Session, user_id: UUID, data: ProjectCreate) -> Project:
        """Create a new project linked to an owned client."""
        # Verify client exists and belongs to the user
        client = ClientService.get_client_or_404(db, user_id, data.client_id)

        project = Project(
            user_id=user_id,
            client_id=client.id,
            name=data.name,
            description=data.description,
            contract_value=data.contract_value,
            estimated_remaining_costs=data.estimated_remaining_costs,
            currency=data.currency,
            status=data.status,
            start_date=data.start_date,
            end_date=data.end_date,
        )
        db.add(project)
        db.commit()
        db.refresh(project)
        return project

    @staticmethod
    def get_project_or_404(db: Session, user_id: UUID, project_id: UUID) -> Project:
        """Fetch project by ID enforcing tenant isolation."""
        project = db.execute(
            select(Project).where(and_(Project.id == project_id, Project.user_id == user_id))
        ).scalar_one_or_none()
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found.",
            )
        return project

    @staticmethod
    def list_projects(
        db: Session,
        user_id: UUID,
        client_id: Optional[UUID] = None,
        status_filter: Optional[ProjectStatus] = None,
    ) -> List[ProjectOut]:
        """List user projects with client name and status filtering."""
        stmt = (
            select(Project, Client.name.label("client_name"))
            .join(Client, Project.client_id == Client.id)
            .where(Project.user_id == user_id)
        )
        if client_id:
            stmt = stmt.where(Project.client_id == client_id)
        if status_filter:
            stmt = stmt.where(Project.status == status_filter)
        stmt = stmt.order_by(Project.created_at.desc())

        rows = db.execute(stmt).all()
        results: List[ProjectOut] = []

        for p, client_name in rows:
            results.append(
                ProjectOut(
                    id=p.id,
                    user_id=p.user_id,
                    client_id=p.client_id,
                    client_name=client_name,
                    name=p.name,
                    description=p.description,
                    contract_value=f"{p.contract_value:.2f}",
                    estimated_remaining_costs=f"{p.estimated_remaining_costs:.2f}",
                    currency=p.currency,
                    status=p.status,
                    start_date=p.start_date,
                    end_date=p.end_date,
                    created_at=p.created_at,
                    updated_at=p.updated_at,
                )
            )
        return results

    @staticmethod
    def get_project_detail(db: Session, user_id: UUID, project_id: UUID) -> ProjectDetailOut:
        """Calculate complete financial overview and profitability metrics for a project."""
        project = ProjectService.get_project_or_404(db, user_id, project_id)
        client = ClientService.get_client_or_404(db, user_id, project.client_id)

        # 1. Total Invoiced (Issued / Draft / Paid, excluding Cancelled)
        total_invoiced = db.execute(
            select(func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")))
            .where(
                and_(
                    Invoice.project_id == project.id,
                    Invoice.user_id == user_id,
                    Invoice.status != InvoiceStatus.CANCELLED,
                )
            )
        ).scalar_one()

        # 2. Total Cash Received (Allocations to this project's invoices)
        total_received = db.execute(
            select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
            .select_from(PaymentAllocation)
            .join(Invoice, PaymentAllocation.invoice_id == Invoice.id)
            .where(
                and_(
                    Invoice.project_id == project.id,
                    Invoice.user_id == user_id,
                )
            )
        ).scalar_one()

        # 3. Costs Incurred (Expenses allocated to this project)
        costs_incurred = db.execute(
            select(func.coalesce(func.sum(ExpenseAllocation.allocated_amount), Decimal("0.00")))
            .select_from(ExpenseAllocation)
            .join(Expense, ExpenseAllocation.expense_id == Expense.id)
            .where(
                and_(
                    ExpenseAllocation.project_id == project.id,
                    Expense.user_id == user_id,
                )
            )
        ).scalar_one()

        # 4. Costs Paid (Proportion of actual payments made for allocated expenses)
        # For each allocated expense, calculate proportional paid amount
        expense_allocs = db.execute(
            select(ExpenseAllocation, Expense)
            .join(Expense, ExpenseAllocation.expense_id == Expense.id)
            .where(
                and_(
                    ExpenseAllocation.project_id == project.id,
                    Expense.user_id == user_id,
                )
            )
        ).all()

        costs_paid = Decimal("0.00")
        for alloc, exp in expense_allocs:
            if exp.total_amount > Decimal("0.00"):
                paid_sum = db.execute(
                    select(func.coalesce(func.sum(ExpensePayment.amount), Decimal("0.00")))
                    .where(ExpensePayment.expense_id == exp.id)
                ).scalar_one()
                # Proportional allocation of paid cash
                prop = (alloc.allocated_amount / exp.total_amount) * paid_sum
                costs_paid += prop

        costs_paid = costs_paid.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # 5. Outstanding Invoices
        outstanding_invoices = total_invoiced - total_received
        if outstanding_invoices < Decimal("0.00"):
            outstanding_invoices = Decimal("0.00")

        # 6. Current Net Cash Flow = Received - Paid
        net_cash_flow = total_received - costs_paid

        # 7. Estimated Total Profit = Contract Value - (Costs Incurred + Estimated Remaining Costs)
        estimated_total_profit = project.contract_value - (costs_incurred + project.estimated_remaining_costs)

        # 8. Estimated Profit Margin % = (Profit / Contract Value) * 100
        # Undefined (None) if contract_value <= 0 (Rule 3)
        margin_percent_str: Optional[str] = None
        if project.contract_value > Decimal("0.00"):
            margin = (estimated_total_profit / project.contract_value) * Decimal("100.00")
            margin_percent_str = f"{margin:.2f}"

        return ProjectDetailOut(
            id=project.id,
            user_id=project.user_id,
            client_id=project.client_id,
            client_name=client.name,
            name=project.name,
            description=project.description,
            contract_value=f"{project.contract_value:.2f}",
            estimated_remaining_costs=f"{project.estimated_remaining_costs:.2f}",
            currency=project.currency,
            status=project.status,
            start_date=project.start_date,
            end_date=project.end_date,
            created_at=project.created_at,
            updated_at=project.updated_at,
            total_invoiced=f"{total_invoiced:.2f}",
            total_received=f"{total_received:.2f}",
            costs_incurred=f"{costs_incurred:.2f}",
            costs_paid=f"{costs_paid:.2f}",
            outstanding_invoices=f"{outstanding_invoices:.2f}",
            net_cash_flow=f"{net_cash_flow:.2f}",
            estimated_total_profit=f"{estimated_total_profit:.2f}",
            estimated_profit_margin_percent=margin_percent_str,
        )

    @staticmethod
    def update_project(db: Session, user_id: UUID, project_id: UUID, data: ProjectUpdate) -> Project:
        """Update project fields."""
        project = ProjectService.get_project_or_404(db, user_id, project_id)

        if data.name is not None:
            project.name = data.name
        if data.description is not None:
            project.description = data.description
        if data.contract_value is not None:
            project.contract_value = data.contract_value
        if data.estimated_remaining_costs is not None:
            project.estimated_remaining_costs = data.estimated_remaining_costs
        if data.currency is not None:
            project.currency = data.currency
        if data.status is not None:
            project.status = data.status
        if data.start_date is not None:
            project.start_date = data.start_date
        if data.end_date is not None:
            project.end_date = data.end_date

        db.commit()
        db.refresh(project)
        return project

