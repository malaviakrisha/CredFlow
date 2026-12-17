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
from app.services.ledger import LedgerTotals, money, workspace_ledger, require_workspace_currency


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
            currency=require_workspace_currency(db, user_id, data.currency),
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
    def project_detail(project: Project, client_name: str, totals: LedgerTotals) -> ProjectDetailOut:
        """Render explicitly separate accrual, cash and open balance metrics."""
        estimated_total_profit = project.contract_value - (totals.costs_incurred + project.estimated_remaining_costs)
        margin = money(estimated_total_profit / project.contract_value * 100) if project.contract_value > 0 else None
        return ProjectDetailOut(
            id=project.id,
            user_id=project.user_id,
            client_id=project.client_id,
            client_name=client_name,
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
            total_invoiced=f"{totals.total_invoiced:.2f}",
            total_received=f"{totals.allocated_receipts:.2f}",
            costs_incurred=f"{totals.costs_incurred:.2f}",
            costs_paid=f"{totals.costs_paid:.2f}",
            outstanding_invoices=f"{totals.outstanding:.2f}",
            disputed_balance=f"{totals.disputed:.2f}",
            net_cash_flow=f"{money(totals.allocated_receipts - totals.costs_paid):.2f}",
            estimated_total_profit=f"{money(estimated_total_profit):.2f}",
            estimated_profit_margin_percent=f"{margin:.2f}" if margin is not None else None,
        )

    @staticmethod
    def get_project_detail(db: Session, user_id: UUID, project_id: UUID) -> ProjectDetailOut:
        """Fetch an owned project's profitability without currency mixing."""
        project = ProjectService.get_project_or_404(db, user_id, project_id)
        client = ClientService.get_client_or_404(db, user_id, project.client_id)
        snap = workspace_ledger(db, user_id, currency_override=project.currency)
        return ProjectService.project_detail(project, client.name, snap.projects.get(project.id, LedgerTotals()))

    @staticmethod
    def update_project(db: Session, user_id: UUID, project_id: UUID, data: ProjectUpdate) -> Project:
        """Update project fields."""
        project = ProjectService.get_project_or_404(db, user_id, project_id)

        fields = data.model_fields_set
        start_date = data.start_date if "start_date" in fields else project.start_date
        end_date = data.end_date if "end_date" in fields else project.end_date
        if start_date and end_date and start_date > end_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="End date must be on or after the start date.",
            )

        if data.name is not None:
            project.name = data.name
        if "description" in fields:
            project.description = data.description
        if data.contract_value is not None:
            project.contract_value = data.contract_value
        if data.estimated_remaining_costs is not None:
            project.estimated_remaining_costs = data.estimated_remaining_costs
        if data.currency is not None and data.currency != project.currency:
            raise HTTPException(409, detail="Project currency cannot be changed after creation.")
        if data.status is not None:
            project.status = data.status
        if "start_date" in fields:
            project.start_date = start_date
        if "end_date" in fields:
            project.end_date = end_date

        db.commit()
        db.refresh(project)
        return project

