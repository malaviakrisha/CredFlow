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
from app.models.payment import PaymentAllocation
from app.schemas.client import ClientCreate, ClientUpdate, ClientListItem, ClientDetailOut, ProjectBrief


class ClientService:
    @staticmethod
    def create_client(db: Session, user_id: UUID, data: ClientCreate) -> Client:
        """Create a client, ensuring name uniqueness per user."""
        existing = db.execute(
            select(Client).where(
                and_(Client.user_id == user_id, Client.name.ilike(data.name))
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

        for c in clients:
            # Calculate total invoiced for this client
            total_invoiced = db.execute(
                select(func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")))
                .where(
                    and_(
                        Invoice.client_id == c.id,
                        Invoice.user_id == user_id,
                        Invoice.status.in_([InvoiceStatus.ISSUED, InvoiceStatus.DRAFT]),
                    )
                )
            ).scalar_one()

            # Calculate total payments allocated to this client's invoices
            total_received = db.execute(
                select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
                .select_from(PaymentAllocation)
                .join(Invoice, PaymentAllocation.invoice_id == Invoice.id)
                .where(and_(Invoice.client_id == c.id, Invoice.user_id == user_id))
            ).scalar_one()

            active_projects = db.execute(
                select(func.count(Project.id)).where(
                    and_(
                        Project.client_id == c.id,
                        Project.user_id == user_id,
                        Project.status == ProjectStatus.ACTIVE,
                    )
                )
            ).scalar_one()

            outstanding = total_invoiced - total_received
            if outstanding < Decimal("0.00"):
                outstanding = Decimal("0.00")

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
                total_billed=f"{total_invoiced:.2f}",
                total_received=f"{total_received:.2f}",
                outstanding_balance=f"{outstanding:.2f}",
                active_projects_count=active_projects,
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

        total_invoiced = db.execute(
            select(func.coalesce(func.sum(Invoice.total_amount), Decimal("0.00")))
            .where(
                and_(
                    Invoice.client_id == client.id,
                    Invoice.user_id == user_id,
                    Invoice.status != InvoiceStatus.CANCELLED,
                )
            )
        ).scalar_one()

        total_received = db.execute(
            select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
            .select_from(PaymentAllocation)
            .join(Invoice, PaymentAllocation.invoice_id == Invoice.id)
            .where(and_(Invoice.client_id == client.id, Invoice.user_id == user_id))
        ).scalar_one()

        outstanding = total_invoiced - total_received
        if outstanding < Decimal("0.00"):
            outstanding = Decimal("0.00")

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
            total_billed=f"{total_invoiced:.2f}",
            total_received=f"{total_received:.2f}",
            outstanding_balance=f"{outstanding:.2f}",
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
                        Client.name.ilike(data.name),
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

        if data.email is not None:
            client.email = data.email
        if data.phone is not None:
            client.phone = data.phone
        if data.billing_address is not None:
            client.billing_address = data.billing_address
        if data.is_archived is not None:
            client.is_archived = data.is_archived

        db.commit()
        db.refresh(client)
        return client

