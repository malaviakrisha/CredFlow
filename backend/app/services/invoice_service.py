"""Invoice management service enforcing strict Decimal arithmetic and dynamic derived statuses."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.invoice import Invoice, InvoiceItem, InvoiceStatus
from app.models.payment import Payment, PaymentAllocation
from app.models.project import Project
from app.schemas.invoice import (
    InvoiceAllocationBrief,
    InvoiceCreate,
    InvoiceDetailOut,
    InvoiceItemOut,
    InvoiceOut,
    InvoiceUpdate,
)
from app.services.project_service import ProjectService
from app.services.ledger import MAX_MONEY, active_invoice_allocations, lock_workspace, require_workspace_currency


class InvoiceService:
    @staticmethod
    def calculate_derived_status(
        invoice: Invoice,
        allocated_amount: Decimal,
        today: Optional[date] = None,
    ) -> Tuple[str, Decimal, Decimal]:
        """Compute dynamic derived status (PAID, PARTIALLY_PAID, OVERDUE, ISSUED, etc.)
        
        Returns: (derived_status, amount_paid, amount_due)
        """
        if today is None:
            today = date.today()

        amount_paid = allocated_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        amount_due = (invoice.total_amount - amount_paid).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount_due < Decimal("0.00"):
            amount_due = Decimal("0.00")

        # Inactive or non-payable statuses take precedence
        if invoice.status in [InvoiceStatus.CANCELLED, InvoiceStatus.DISPUTED, InvoiceStatus.WRITTEN_OFF, InvoiceStatus.DRAFT]:
            return invoice.status.value.upper(), amount_paid, amount_due

        if amount_due == Decimal("0.00"):
            return "PAID", amount_paid, amount_due
        elif amount_paid > Decimal("0.00"):
            if today > invoice.due_date:
                return "OVERDUE", amount_paid, amount_due
            return "PARTIALLY_PAID", amount_paid, amount_due
        elif today > invoice.due_date:
            return "OVERDUE", amount_paid, amount_due
        else:
            return "ISSUED", amount_paid, amount_due

    @staticmethod
    def create_invoice(db: Session, user_id: UUID, data: InvoiceCreate, *, commit: bool = True) -> Invoice:
        """Create invoice with line items, enforcing ownership and Decimal precision."""
        lock_workspace(db, user_id)
        project = ProjectService.get_project_or_404(db, user_id, data.project_id)
        currency = require_workspace_currency(db, user_id, data.currency)
        if project.currency != currency:
            raise HTTPException(422, detail="Invoice and project currency must match.")

        # Check unique invoice number per user
        existing = db.execute(
            select(Invoice).where(
                and_(
                    Invoice.user_id == user_id,
                    func.lower(Invoice.invoice_number) == data.invoice_number.lower(),
                )
            )
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Invoice number '{data.invoice_number}' already exists in your workspace.",
            )

        # Calculate line item amounts strictly with Decimal
        calculated_items: List[InvoiceItem] = []
        subtotal = Decimal("0.00")
        tax_total = Decimal("0.00")

        for item in data.items:
            item_subtotal = (item.quantity * item.unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            item_tax = (item_subtotal * (item.tax_rate / Decimal("100.00"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            item_total = item_subtotal + item_tax

            subtotal += item_subtotal
            tax_total += item_tax

            inv_item = InvoiceItem(
                description=item.description,
                quantity=item.quantity,
                unit_price=item.unit_price,
                tax_rate=item.tax_rate,
                total_amount=item_total,
            )
            calculated_items.append(inv_item)

        total_amount = subtotal + tax_total
        if not Decimal('0.00') < total_amount <= MAX_MONEY:
            raise HTTPException(422, detail="Invoice total must be positive and fit the supported amount range.")

        invoice = Invoice(
            user_id=user_id,
            project_id=project.id,
            client_id=project.client_id,
            invoice_number=data.invoice_number,
            issue_date=data.issue_date,
            due_date=data.due_date,
            subtotal=subtotal,
            tax_amount=tax_total,
            total_amount=total_amount,
            status=InvoiceStatus.ISSUED,
            currency=currency,
            notes=data.notes,
            items=calculated_items,
        )

        db.add(invoice)
        if commit:
            db.commit()
            db.refresh(invoice)
        else:
            db.flush()
        return invoice

    @staticmethod
    def get_invoice_or_404(db: Session, user_id: UUID, invoice_id: UUID) -> Invoice:
        """Fetch invoice enforcing user ownership."""
        invoice = db.execute(
            select(Invoice).where(and_(Invoice.id == invoice_id, Invoice.user_id == user_id))
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if not invoice:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invoice not found.",
            )
        return invoice

    @staticmethod
    def list_invoices(
        db: Session,
        user_id: UUID,
        project_id: Optional[UUID] = None,
        client_id: Optional[UUID] = None,
        status_filter: Optional[InvoiceStatus] = None,
        derived_status_filter: Optional[str] = None,
    ) -> List[InvoiceOut]:
        """List invoices with joined names and dynamic payment statuses."""
        alloc = active_invoice_allocations(user_id)
        stmt = (
            select(Invoice, Project.name.label("project_name"), Client.name.label("client_name"),
                   func.coalesce(alloc.c.amount, Decimal("0.00")))
            .outerjoin(alloc, alloc.c.invoice_id == Invoice.id)
            .join(Project, Invoice.project_id == Project.id)
            .join(Client, Invoice.client_id == Client.id)
            .where(Invoice.user_id == user_id)
        )
        if project_id:
            stmt = stmt.where(Invoice.project_id == project_id)
        if client_id:
            stmt = stmt.where(Invoice.client_id == client_id)
        if status_filter:
            stmt = stmt.where(Invoice.status == status_filter)
        stmt = stmt.order_by(Invoice.issue_date.desc(), Invoice.created_at.desc())

        rows = db.execute(stmt).all()
        results: List[InvoiceOut] = []

        for inv, proj_name, client_name, allocated_sum in rows:
            derived_status, amount_paid, amount_due = InvoiceService.calculate_derived_status(
                inv, allocated_sum
            )

            if derived_status_filter and derived_status.upper() != derived_status_filter.strip().upper():
                continue

            results.append(
                InvoiceOut(
                    id=inv.id,
                    user_id=inv.user_id,
                    project_id=inv.project_id,
                    project_name=proj_name,
                    client_id=inv.client_id,
                    client_name=client_name,
                    invoice_number=inv.invoice_number,
                    issue_date=inv.issue_date,
                    due_date=inv.due_date,
                    subtotal=f"{inv.subtotal:.2f}",
                    tax_amount=f"{inv.tax_amount:.2f}",
                    total_amount=f"{inv.total_amount:.2f}",
                    status=inv.status,
                    derived_status=derived_status,
                    amount_paid=f"{amount_paid:.2f}",
                    amount_due=f"{amount_due:.2f}",
                    currency=inv.currency,
                    notes=inv.notes,
                    created_at=inv.created_at,
                    updated_at=inv.updated_at,
                )
            )

        return results

    @staticmethod
    def get_invoice_detail(db: Session, user_id: UUID, invoice_id: UUID) -> InvoiceDetailOut:
        """Fetch invoice detail with line items and allocation history."""
        invoice = InvoiceService.get_invoice_or_404(db, user_id, invoice_id)
        project = ProjectService.get_project_or_404(db, user_id, invoice.project_id)
        client = db.execute(select(Client).where(Client.id == invoice.client_id)).scalar_one()

        # Query items
        items = db.execute(
            select(InvoiceItem).where(InvoiceItem.invoice_id == invoice.id)
        ).scalars().all()

        # Query allocations with payment date
        alloc_rows = db.execute(
            select(PaymentAllocation, Payment.payment_date)
            .join(Payment, PaymentAllocation.payment_id == Payment.id)
            .where(
                and_(
                    PaymentAllocation.invoice_id == invoice.id,
                    Payment.user_id == user_id,
                    Payment.currency == invoice.currency,
                    Payment.is_reversed.is_(False),
                )
            )
            .order_by(Payment.payment_date.desc())
        ).all()

        allocated_sum = sum((a.allocated_amount for a, _ in alloc_rows), Decimal("0.00"))
        derived_status, amount_paid, amount_due = InvoiceService.calculate_derived_status(
            invoice, allocated_sum
        )

        items_out = [
            InvoiceItemOut(
                id=item.id,
                invoice_id=item.invoice_id,
                description=item.description,
                quantity=f"{item.quantity:.2f}",
                unit_price=f"{item.unit_price:.2f}",
                tax_rate=f"{item.tax_rate:.2f}",
                total_amount=f"{item.total_amount:.2f}",
            )
            for item in items
        ]

        allocations_out = [
            InvoiceAllocationBrief(
                payment_id=alloc.payment_id,
                payment_date=p_date,
                allocated_amount=f"{alloc.allocated_amount:.2f}",
            )
            for alloc, p_date in alloc_rows
        ]

        return InvoiceDetailOut(
            id=invoice.id,
            user_id=invoice.user_id,
            project_id=invoice.project_id,
            project_name=project.name,
            client_id=invoice.client_id,
            client_name=client.name,
            invoice_number=invoice.invoice_number,
            issue_date=invoice.issue_date,
            due_date=invoice.due_date,
            subtotal=f"{invoice.subtotal:.2f}",
            tax_amount=f"{invoice.tax_amount:.2f}",
            total_amount=f"{invoice.total_amount:.2f}",
            status=invoice.status,
            derived_status=derived_status,
            amount_paid=f"{amount_paid:.2f}",
            amount_due=f"{amount_due:.2f}",
            currency=invoice.currency,
            notes=invoice.notes,
            created_at=invoice.created_at,
            updated_at=invoice.updated_at,
            items=items_out,
            allocations=allocations_out,
        )

    @staticmethod
    def update_invoice(db: Session, user_id: UUID, invoice_id: UUID, data: InvoiceUpdate) -> Invoice:
        """Update invoice metadata or status."""
        lock_workspace(db, user_id)
        invoice = InvoiceService.get_invoice_or_404(db, user_id, invoice_id)

        if data.due_date is not None:
            if data.due_date < invoice.issue_date:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="due_date cannot be earlier than issue_date.",
                )
            invoice.due_date = data.due_date

        if data.status is not None and invoice.status != data.status:
            if data.status in (InvoiceStatus.CANCELLED, InvoiceStatus.WRITTEN_OFF, InvoiceStatus.DRAFT):
                alloc = active_invoice_allocations(user_id)
                if db.scalar(select(alloc.c.amount).where(alloc.c.invoice_id == invoice.id)):
                    raise HTTPException(409, detail="This invoice has a recorded receipt. Reconcile the receipt before closing it.")
            invoice.status = data.status

        if data.notes is not None:
            invoice.notes = data.notes

        db.commit()
        db.refresh(invoice)
        return invoice

