"""Client management service enforcing tenant isolation and financial rollups."""

from uuid import UUID
from typing import List, Optional
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import select, func, and_
from fastapi import HTTPException, status

from app.models.client import Client
from app.models.project import Project, ProjectStatus
from app.models.invoice import Invoice, InvoiceStatus
from app.services.ledger import LedgerTotals, workspace_ledger
from app.schemas.client import ClientCreate, ClientUpdate, ClientListItem, ClientDetailOut, ProjectBrief


class ClientService:
    @staticmethod
    def create_client(db: Session, user_id: UUID, data: ClientCreate) -> Client:
        """Create a client, ensuring name uniqueness per user."""
        existing = db.execute(
            select(Client).where(
                and_(Client.user_id == user_id, func.lower(Client.name) == data.name.lower())
            )
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A client with the name '{data.name}' already exists in your workspace.",
            )

        client = Client(
            user_id=user_id,
            name=data.name,
            email=data.email,
            phone=data.phone,
            billing_address=data.billing_address,
        )
        db.add(client)
        db.commit()
        db.refresh(client)
        return client

    @staticmethod
    def get_client_or_404(db: Session, user_id: UUID, client_id: UUID) -> Client:
        """Fetch client by ID enforcing user ownership."""
        client = db.execute(
            select(Client).where(and_(Client.id == client_id, Client.user_id == user_id))
        ).scalar_one_or_none()
        if not client:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Client not found.",
            )
        return client

    @staticmethod
    def list_clients(
        db: Session,
        user_id: UUID,
        include_archived: bool = False,
        search: Optional[str] = None,
    ) -> List[ClientListItem]:
        """List user clients with financial balance rollups."""
        stmt = select(Client).where(Client.user_id == user_id)
        if not include_archived:
            stmt = stmt.where(Client.is_archived.is_(False))
        if search:
            stmt = stmt.where(Client.name.ilike(f"%{search.strip()}%"))
        stmt = stmt.order_by(Client.name.asc())

        clients = db.execute(stmt).scalars().all()
        results: List[ClientListItem] = []

        snapshot = workspace_ledger(db, user_id)
        active_counts = dict(db.execute(
            select(Project.client_id, func.count(Project.id))
            .where(Project.user_id == user_id, Project.status == ProjectStatus.ACTIVE)
            .group_by(Project.client_id)
        ).all())

        for c in clients:
            totals = snapshot.clients.get(c.id, LedgerTotals())
            item = ClientListItem(
                id=c.id,
                user_id=c.user_id,
                name=c.name,
                email=c.email,
                phone=c.phone,
                billing_address=c.billing_address,
                is_archived=c.is_archived,
                created_at=c.created_at,
                updated_at=c.updated_at,
                total_billed=f"{totals.total_invoiced:.2f}",
                total_received=f"{totals.allocated_receipts:.2f}",
                outstanding_balance=f"{totals.outstanding:.2f}",
                disputed_balance=f"{totals.disputed:.2f}",
                currency=snapshot.currency,
                active_projects_count=active_counts.get(c.id, 0),
            )
            results.append(item)

        return results

    @staticmethod
    def get_client_detail(db: Session, user_id: UUID, client_id: UUID) -> ClientDetailOut:
        """Get detailed client record including project breakdown and balances."""
        client = ClientService.get_client_or_404(db, user_id, client_id)

        # Projects under this client
        projects = db.execute(
            select(Project)
            .where(and_(Project.client_id == client.id, Project.user_id == user_id))
            .order_by(Project.created_at.desc())
        ).scalars().all()

        snapshot = workspace_ledger(db, user_id)
        totals = snapshot.clients.get(client.id, LedgerTotals())

        project_briefs = [
            ProjectBrief(
                id=p.id,
                name=p.name,
                contract_value=f"{p.contract_value:.2f}",
                currency=p.currency,
                status=p.status.value,
                start_date=p.start_date.isoformat() if p.start_date else None,
                end_date=p.end_date.isoformat() if p.end_date else None,
            )
            for p in projects
        ]

        return ClientDetailOut(
            id=client.id,
            user_id=client.user_id,
            name=client.name,
            email=client.email,
            phone=client.phone,
            billing_address=client.billing_address,
            is_archived=client.is_archived,
            created_at=client.created_at,
            updated_at=client.updated_at,
            total_billed=f"{totals.total_invoiced:.2f}",
            total_received=f"{totals.allocated_receipts:.2f}",
            outstanding_balance=f"{totals.outstanding:.2f}",
            disputed_balance=f"{totals.disputed:.2f}",
            currency=snapshot.currency,
            projects=project_briefs,
        )

    @staticmethod
    def update_client(db: Session, user_id: UUID, client_id: UUID, data: ClientUpdate) -> Client:
        """Update client metadata or archive status."""
        client = ClientService.get_client_or_404(db, user_id, client_id)

        if data.name and data.name.lower() != client.name.lower():
            existing = db.execute(
                select(Client).where(
                    and_(
                        Client.user_id == user_id,
                        func.lower(Client.name) == data.name.lower(),
                        Client.id != client_id,
                    )
                )
            ).scalar_one_or_none()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Another client named '{data.name}' already exists.",
                )
            client.name = data.name

        if "email" in data.model_fields_set:
            client.email = data.email
        if "phone" in data.model_fields_set:
            client.phone = data.phone
        if "billing_address" in data.model_fields_set:
            client.billing_address = data.billing_address
        if data.is_archived is not None:
            client.is_archived = data.is_archived

        db.commit()
        db.refresh(client)
        return client

