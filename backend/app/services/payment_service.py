"""Payment service handling atomic multi-invoice allocations, reversals, and idempotency protection."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session
from app.services.ledger import OPEN_INVOICE_STATUSES, lock_workspace, require_workspace_currency

from app.models.audit import AuditEvent
from app.models.client import Client
from app.models.invoice import Invoice, InvoiceStatus
from app.models.payment import Payment, PaymentAllocation
from app.schemas.payment import (
    PaymentAllocationOut,
    PaymentCreate,
    PaymentDetailOut,
    PaymentOut,
)
from app.services.client_service import ClientService


class PaymentService:
    @staticmethod
    def create_payment(db: Session, user_id: UUID, data: PaymentCreate) -> Payment:
        """Atomically record an incoming payment with idempotency check and invoice allocation validation."""
        lock_workspace(db, user_id)
        currency = require_workspace_currency(db, user_id, data.currency)
        # 1. Idempotency Check
        if data.idempotency_key:
            existing = db.execute(
                select(Payment).where(
                    and_(
                        Payment.user_id == user_id,
                        Payment.idempotency_key == data.idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing:
                requested = {a.invoice_id: a.allocated_amount for a in data.allocations}
                saved = {a.invoice_id: a.allocated_amount for a in existing.allocations}
                if (len(requested) != len(data.allocations) or requested != saved or
                    (data.client_id is not None and data.client_id != existing.client_id) or
                    (data.amount, data.payment_date, currency, data.payment_method, data.reference_number, data.notes) !=
                    (existing.amount, existing.payment_date, existing.currency, existing.payment_method,
                     existing.reference_number, existing.notes)):
                    raise HTTPException(409, detail="This payment retry key was used with different values.")
                return existing

        # 2. Verify or infer client
        target_client_id = data.client_id
        if not target_client_id and data.allocations:
            first_inv = db.execute(
                select(Invoice).where(
                    and_(Invoice.id == data.allocations[0].invoice_id, Invoice.user_id == user_id)
                )
            ).scalar_one_or_none()
            if first_inv:
                target_client_id = first_inv.client_id

        if not target_client_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="client_id is required or must be inferrable from invoice allocations.",
            )

        client = ClientService.get_client_or_404(db, user_id, target_client_id)

        # 3. Validate total allocations do not exceed payment amount
        total_allocated = sum((a.allocated_amount for a in data.allocations), Decimal("0.00"))
        if total_allocated > data.amount:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Total allocated amount ({total_allocated:.2f}) cannot exceed the payment amount ({data.amount:.2f}).",
            )

        # 4. Validate each invoice allocation does not exceed remaining invoice balance
        if len({a.invoice_id for a in data.allocations}) != len(data.allocations):
            raise HTTPException(422, detail="An invoice can only appear once in a payment allocation.")
        validated_allocations = []
        for alloc in data.allocations:
            invoice = db.execute(
                select(Invoice).where(
                    and_(
                        Invoice.id == alloc.invoice_id,
                        Invoice.user_id == user_id,
                        Invoice.client_id == client.id,
                    )
                )
            ).scalar_one_or_none()

            if not invoice:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Invoice {alloc.invoice_id} not found or does not belong to client '{client.name}'.",
                )

            if invoice.currency != currency:
                raise HTTPException(422, detail="Payment and invoice currency must match.")
            if invoice.status not in OPEN_INVOICE_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Cannot allocate payment to a {invoice.status.value} invoice ({invoice.invoice_number}).",
                )

            # Query existing active allocations
            already_allocated = db.execute(
                select(func.coalesce(func.sum(PaymentAllocation.allocated_amount), Decimal("0.00")))
                .select_from(PaymentAllocation)
                .join(Payment, PaymentAllocation.payment_id == Payment.id)
                .where(
                    and_(
                        PaymentAllocation.invoice_id == invoice.id,
                        Payment.user_id == user_id,
                        Payment.currency == currency,
                        Payment.is_reversed.is_(False),
                    )
                )
            ).scalar_one()

            remaining_balance = invoice.total_amount - already_allocated
            if alloc.allocated_amount > remaining_balance:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"Allocated amount ({alloc.allocated_amount:.2f}) exceeds outstanding balance "
                        f"({remaining_balance:.2f}) for invoice '{invoice.invoice_number}'."
                    ),
                )

            validated_allocations.append((invoice, alloc.allocated_amount))

        # 5. Insert Payment and Allocations within atomic transaction
        payment = Payment(
            user_id=user_id,
            client_id=client.id,
            amount=data.amount,
            payment_date=data.payment_date,
            payment_method=data.payment_method,
            reference_number=data.reference_number,
            currency=currency,
            notes=data.notes,
            idempotency_key=data.idempotency_key,
            is_reversed=False,
        )
        db.add(payment)
        db.flush()  # populate payment.id

        for inv, amount in validated_allocations:
            allocation = PaymentAllocation(
                payment_id=payment.id,
                invoice_id=inv.id,
                allocated_amount=amount,
            )
            db.add(allocation)

        db.commit()
        db.refresh(payment)
        return payment

    @staticmethod
    def get_payment_or_404(db: Session, user_id: UUID, payment_id: UUID) -> Payment:
        """Fetch payment enforcing user ownership."""
        payment = db.execute(
            select(Payment).where(and_(Payment.id == payment_id, Payment.user_id == user_id))
        ).scalar_one_or_none()
        if not payment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment not found.",
            )
        return payment

    @staticmethod
    def reverse_payment(db: Session, user_id: UUID, payment_id: UUID) -> Payment:
        """Reverse an erroneous receipt; this does not disburse a refund."""
        lock_workspace(db, user_id)
        payment = PaymentService.get_payment_or_404(db, user_id, payment_id)

        if payment.is_reversed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This payment has already been reversed.",
            )

        now = datetime.now(timezone.utc)
        payment.is_reversed = True
        payment.reversed_at = now

        # Record audit event
        audit = AuditEvent(
            user_id=user_id,
            entity_name="payment",
            entity_id=payment.id,
            action="reverse",
            changes={
                "amount": f"{payment.amount:.2f}",
                "reversed_at": now.isoformat(),
            },
        )
        db.add(audit)

        db.commit()
        db.refresh(payment)
        return payment

    @staticmethod
    def list_payments(
        db: Session,
        user_id: UUID,
        client_id: Optional[UUID] = None,
    ) -> List[PaymentOut]:
        """List payments with client names."""
        stmt = (
            select(Payment, Client.name.label("client_name"))
            .join(Client, Payment.client_id == Client.id)
            .where(Payment.user_id == user_id)
        )
        if client_id:
            stmt = stmt.where(Payment.client_id == client_id)
        stmt = stmt.order_by(Payment.payment_date.desc(), Payment.created_at.desc())

        rows = db.execute(stmt).all()
        return [
            PaymentOut(
                id=p.id,
                user_id=p.user_id,
                client_id=p.client_id,
                client_name=client_name,
                amount=f"{p.amount:.2f}",
                payment_date=p.payment_date,
                payment_method=p.payment_method,
                reference_number=p.reference_number,
                currency=p.currency,
                notes=p.notes,
                idempotency_key=p.idempotency_key,
                is_reversed=p.is_reversed,
                reversed_at=p.reversed_at,
                created_at=p.created_at,
            )
            for p, client_name in rows
        ]

    @staticmethod
    def get_payment_detail(db: Session, user_id: UUID, payment_id: UUID) -> PaymentDetailOut:
        """Fetch payment detail with allocations list and unallocated balance."""
        payment = PaymentService.get_payment_or_404(db, user_id, payment_id)
        client = ClientService.get_client_or_404(db, user_id, payment.client_id)

        # Query allocations with invoice numbers
        alloc_rows = db.execute(
            select(PaymentAllocation, Invoice.invoice_number)
            .join(Invoice, PaymentAllocation.invoice_id == Invoice.id)
            .where(PaymentAllocation.payment_id == payment.id)
        ).all()

        allocated_total = sum((a.allocated_amount for a, _ in alloc_rows), Decimal("0.00"))
        unallocated = payment.amount - allocated_total
        if unallocated < Decimal("0.00") or payment.is_reversed:
            unallocated = Decimal("0.00")

        allocations_out = [
            PaymentAllocationOut(
                id=a.id,
                payment_id=a.payment_id,
                invoice_id=a.invoice_id,
                invoice_number=inv_num,
                allocated_amount=f"{a.allocated_amount:.2f}",
                created_at=a.created_at,
            )
            for a, inv_num in alloc_rows
        ]

        return PaymentDetailOut(
            id=payment.id,
            user_id=payment.user_id,
            client_id=payment.client_id,
            client_name=client.name,
            amount=f"{payment.amount:.2f}",
            payment_date=payment.payment_date,
            payment_method=payment.payment_method,
            reference_number=payment.reference_number,
            currency=payment.currency,
            notes=payment.notes,
            idempotency_key=payment.idempotency_key,
            is_reversed=payment.is_reversed,
            reversed_at=payment.reversed_at,
            created_at=payment.created_at,
            allocations=allocations_out,
            allocated_total=f"{allocated_total:.2f}",
            unallocated_amount=f"{unallocated:.2f}",
        )

