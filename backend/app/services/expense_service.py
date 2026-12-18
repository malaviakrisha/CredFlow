"""Expense management service enforcing strict Decimal arithmetic, project cost allocations, and cash outflow tracking."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.expense import Expense, ExpenseAllocation, ExpenseCategory, ExpensePayment, ExpenseStatus
from app.models.project import Project
from app.schemas.expense import (
    ExpenseAllocationCreate,
    ExpenseAllocationOut,
    ExpenseCreate,
    ExpenseDetailOut,
    ExpenseOut,
    ExpensePaymentCreate,
    ExpensePaymentOut,
    ExpenseUpdate,
)
from app.services.project_service import ProjectService
from app.services.ledger import lock_workspace, require_workspace_currency


class ExpenseService:
    @staticmethod
    def calculate_derived_status(
        expense: Expense,
        paid_amount: Decimal,
    ) -> Tuple[str, Decimal, Decimal]:
        """Compute dynamic derived status (PAID, PARTIALLY_PAID, INCURRED, CANCELLED).

        Returns: (derived_status, amount_paid, amount_remaining)
        """
        amount_paid = paid_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        amount_remaining = (expense.total_amount - amount_paid).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if amount_remaining < Decimal("0.00"):
            amount_remaining = Decimal("0.00")

        if expense.status == ExpenseStatus.CANCELLED:
            return "CANCELLED", amount_paid, amount_remaining

        if amount_remaining == Decimal("0.00") and expense.total_amount > Decimal("0.00"):
            return "PAID", amount_paid, amount_remaining
        elif amount_paid > Decimal("0.00"):
            return "PARTIALLY_PAID", amount_paid, amount_remaining
        else:
            return "INCURRED", amount_paid, amount_remaining

    @staticmethod
    def create_expense(db: Session, user_id: UUID, data: ExpenseCreate, *, commit: bool = True) -> ExpenseDetailOut:
        """Create a new business expense with optional project split allocations."""
        lock_workspace(db, user_id)
        currency = require_workspace_currency(db, user_id, data.currency)
        # 1. Validate allocations if provided
        if data.allocations:
            # Check duplicate project IDs
            project_ids = [a.project_id for a in data.allocations]
            if len(project_ids) != len(set(project_ids)):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Duplicate project IDs are not allowed in allocations. Each project can only be allocated once per expense.",
                )

            total_allocated = sum((a.allocated_amount for a in data.allocations), Decimal("0.00"))
            if total_allocated > data.total_amount:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Total allocated amount ({total_allocated:.2f}) exceeds expense total ({data.total_amount:.2f}).",
                )

            # Ensure all projects belong to the user
            for a in data.allocations:
                project = ProjectService.get_project_or_404(db, user_id, a.project_id)
                if project.currency != currency:
                    raise HTTPException(422, detail="Expense and project currency must match.")

        # 2. Create Expense record
        expense = Expense(
            user_id=user_id,
            vendor_name=data.vendor_name,
            category=data.category,
            description=data.description,
            total_amount=data.total_amount,
            currency=currency,
            incurred_date=data.incurred_date,
            status=ExpenseStatus.INCURRED,
        )
        db.add(expense)
        db.flush()

        # 3. Insert allocations
        if data.allocations:
            for a in data.allocations:
                alloc = ExpenseAllocation(
                    expense_id=expense.id,
                    project_id=a.project_id,
                    allocated_amount=a.allocated_amount,
                )
                db.add(alloc)

        # Build the response in the write transaction. If a read fails, the
        # request's session can roll back the expense and its allocations.
        db.flush()
        result = ExpenseService.get_expense_detail(db, user_id, expense.id)
        if commit:
            db.commit()
        return result

    @staticmethod
    def get_expense_or_404(db: Session, user_id: UUID, expense_id: UUID) -> Expense:
        """Fetch expense by ID verifying tenant ownership."""
        expense = db.execute(
            select(Expense).where(and_(Expense.id == expense_id, Expense.user_id == user_id))
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if not expense:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Expense not found.",
            )
        return expense

    @staticmethod
    def get_expense_detail(db: Session, user_id: UUID, expense_id: UUID) -> ExpenseDetailOut:
        """Fetch complete expense detail including allocations, payments, and derived statuses."""
        expense = ExpenseService.get_expense_or_404(db, user_id, expense_id)

        # 1. Fetch allocations with project name
        alloc_rows = db.execute(
            select(ExpenseAllocation, Project.name.label("project_name"))
            .join(Project, ExpenseAllocation.project_id == Project.id)
            .where(ExpenseAllocation.expense_id == expense.id)
            .order_by(ExpenseAllocation.created_at.asc())
        ).all()

        allocations_out: List[ExpenseAllocationOut] = []
        allocated_total = Decimal("0.00")
        for alloc, proj_name in alloc_rows:
            allocated_total += alloc.allocated_amount
            allocations_out.append(
                ExpenseAllocationOut(
                    id=alloc.id,
                    expense_id=alloc.expense_id,
                    project_id=alloc.project_id,
                    project_name=proj_name,
                    allocated_amount=f"{alloc.allocated_amount:.2f}",
                    created_at=alloc.created_at,
                )
            )

        unallocated_amount = expense.total_amount - allocated_total
        if unallocated_amount < Decimal("0.00"):
            unallocated_amount = Decimal("0.00")

        # 2. Fetch payments
        payments = db.execute(
            select(ExpensePayment)
            .where(ExpensePayment.expense_id == expense.id)
            .order_by(ExpensePayment.paid_date.asc(), ExpensePayment.created_at.asc())
        ).scalars().all()

        payments_out: List[ExpensePaymentOut] = []
        paid_total = Decimal("0.00")
        for p in payments:
            paid_total += p.amount
            payments_out.append(
                ExpensePaymentOut(
                    id=p.id,
                    expense_id=p.expense_id,
                    amount=f"{p.amount:.2f}",
                    paid_date=p.paid_date,
                    payment_method=p.payment_method,
                    reference_number=p.reference_number,
                    created_at=p.created_at,
                )
            )

        derived_status, amount_paid, amount_remaining = ExpenseService.calculate_derived_status(
            expense, paid_total
        )

        return ExpenseDetailOut(
            id=expense.id,
            user_id=expense.user_id,
            vendor_name=expense.vendor_name,
            category=expense.category,
            description=expense.description,
            total_amount=f"{expense.total_amount:.2f}",
            currency=expense.currency,
            incurred_date=expense.incurred_date,
            status=expense.status,
            derived_status=derived_status,
            created_at=expense.created_at,
            updated_at=expense.updated_at,
            allocations=allocations_out,
            payments=payments_out,
            allocated_total=f"{allocated_total:.2f}",
            unallocated_amount=f"{unallocated_amount:.2f}",
            paid_total=f"{amount_paid:.2f}",
            amount_remaining=f"{amount_remaining:.2f}",
        )

    @staticmethod
    def list_expenses(
        db: Session,
        user_id: UUID,
        category: Optional[ExpenseCategory] = None,
        status_filter: Optional[ExpenseStatus] = None,
        project_id: Optional[UUID] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> List[ExpenseOut]:
        """List expenses for user with optional filtering."""
        payments = (select(ExpensePayment.expense_id, func.sum(ExpensePayment.amount).label('paid'))
                    .group_by(ExpensePayment.expense_id).subquery())
        stmt = (select(Expense, func.coalesce(payments.c.paid, Decimal('0.00')))
                .outerjoin(payments, payments.c.expense_id == Expense.id).where(Expense.user_id == user_id))

        if category is not None:
            stmt = stmt.where(Expense.category == category)
        if status_filter is not None:
            stmt = stmt.where(Expense.status == status_filter)
        if start_date is not None:
            stmt = stmt.where(Expense.incurred_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(Expense.incurred_date <= end_date)
        if project_id is not None:
            stmt = stmt.join(ExpenseAllocation, Expense.id == ExpenseAllocation.expense_id).where(
                ExpenseAllocation.project_id == project_id
            )

        stmt = stmt.order_by(Expense.incurred_date.desc(), Expense.created_at.desc())
        expenses = db.execute(stmt).all()

        results: List[ExpenseOut] = []
        for exp, paid_sum in expenses:
            derived_status, paid_total, remaining = ExpenseService.calculate_derived_status(exp, paid_sum)
            results.append(
                ExpenseOut(
                    id=exp.id,
                    user_id=exp.user_id,
                    vendor_name=exp.vendor_name,
                    category=exp.category,
                    description=exp.description,
                    total_amount=f"{exp.total_amount:.2f}",
                    currency=exp.currency,
                    incurred_date=exp.incurred_date,
                    status=exp.status,
                    derived_status=derived_status,
                    paid_total=f"{paid_total:.2f}",
                    amount_remaining=f"{remaining:.2f}",
                    created_at=exp.created_at,
                    updated_at=exp.updated_at,
                )
            )
        return results

    @staticmethod
    def update_expense(
        db: Session,
        user_id: UUID,
        expense_id: UUID,
        data: ExpenseUpdate,
    ) -> ExpenseDetailOut:
        """Update mutable expense metadata; payment state follows payments."""
        lock_workspace(db, user_id)
        expense = ExpenseService.get_expense_or_404(db, user_id, expense_id)

        if data.vendor_name is not None:
            expense.vendor_name = data.vendor_name
        if data.category is not None:
            expense.category = data.category
        if data.description is not None:
            expense.description = data.description
        if data.incurred_date is not None:
            expense.incurred_date = data.incurred_date
        if data.status is not None and data.status != expense.status:
            if data.status != ExpenseStatus.CANCELLED:
                raise HTTPException(422, detail="Record or correct a payment instead of changing the paid status.")
            ExpenseService.ensure_can_cancel(db, expense.id)
            expense.status = ExpenseStatus.CANCELLED

        db.commit()
        return ExpenseService.get_expense_detail(db, user_id, expense.id)

    @staticmethod
    def delete_expense(db: Session, user_id: UUID, expense_id: UUID) -> None:
        """Soft-cancel an expense without deleting an actual cash movement."""
        lock_workspace(db, user_id)
        expense = ExpenseService.get_expense_or_404(db, user_id, expense_id)
        ExpenseService.ensure_can_cancel(db, expense.id)
        expense.status = ExpenseStatus.CANCELLED
        db.commit()

    @staticmethod
    def ensure_can_cancel(db: Session, expense_id: UUID) -> None:
        if db.scalar(select(ExpensePayment.id).where(ExpensePayment.expense_id == expense_id).limit(1)):
            raise HTTPException(409, detail="This expense has a recorded payment. Do not cancel a real cash movement.")

    @staticmethod
    def set_allocations(
        db: Session,
        user_id: UUID,
        expense_id: UUID,
        allocations: List[ExpenseAllocationCreate],
    ) -> ExpenseDetailOut:
        """Atomically set/replace project allocations for an expense."""
        lock_workspace(db, user_id)
        expense = ExpenseService.get_expense_or_404(db, user_id, expense_id)

        if expense.status == ExpenseStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot allocate costs for a cancelled expense.",
            )

        if allocations:
            # Check duplicate project IDs
            project_ids = [a.project_id for a in allocations]
            if len(project_ids) != len(set(project_ids)):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Duplicate project IDs are not allowed in allocations.",
                )

            total_allocated = sum((a.allocated_amount for a in allocations), Decimal("0.00"))
            if total_allocated > expense.total_amount:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Total allocated amount ({total_allocated:.2f}) exceeds expense total ({expense.total_amount:.2f}).",
                )

            # Ensure all projects belong to the user
            for a in allocations:
                project = ProjectService.get_project_or_404(db, user_id, a.project_id)
                if project.currency != expense.currency:
                    raise HTTPException(422, detail="Expense and project currency must match.")

        # Delete existing allocations
        db.query(ExpenseAllocation).filter(ExpenseAllocation.expense_id == expense.id).delete()

        # Insert new allocations
        for a in allocations:
            alloc = ExpenseAllocation(
                expense_id=expense.id,
                project_id=a.project_id,
                allocated_amount=a.allocated_amount,
            )
            db.add(alloc)

        db.commit()
        return ExpenseService.get_expense_detail(db, user_id, expense.id)

    @staticmethod
    def create_expense_payment(
        db: Session,
        user_id: UUID,
        expense_id: UUID,
        data: ExpensePaymentCreate,
    ) -> ExpensePaymentOut:
        """Record cash disbursed for an incurred expense."""
        lock_workspace(db, user_id)
        expense = ExpenseService.get_expense_or_404(db, user_id, expense_id)
        require_workspace_currency(db, user_id, expense.currency)
        if data.idempotency_key:
            prior = db.scalar(select(ExpensePayment).where(
                ExpensePayment.expense_id == expense.id, ExpensePayment.idempotency_key == data.idempotency_key))
            if prior is not None:
                if (prior.amount, prior.paid_date, prior.payment_method, prior.reference_number) != (
                    data.amount, data.paid_date, data.payment_method, data.reference_number
                ):
                    raise HTTPException(409, detail="This payment retry key was used with different values.")
                return ExpenseService.payment_out(prior)

        if expense.status == ExpenseStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot record payment for a cancelled expense.",
            )

        # Current total paid
        current_paid = db.execute(
            select(func.coalesce(func.sum(ExpensePayment.amount), Decimal("0.00")))
            .where(ExpensePayment.expense_id == expense.id)
        ).scalar_one()

        remaining = expense.total_amount - current_paid
        if data.amount > remaining:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Payment amount ({data.amount:.2f}) exceeds remaining expense balance ({remaining:.2f}).",
            )

        payment = ExpensePayment(
            expense_id=expense.id,
            amount=data.amount,
            paid_date=data.paid_date,
            idempotency_key=data.idempotency_key,
            payment_method=data.payment_method,
            reference_number=data.reference_number,
        )
        db.add(payment)

        # Update expense status based on payment progression
        new_total_paid = current_paid + data.amount
        if new_total_paid >= expense.total_amount:
            expense.status = ExpenseStatus.PAID
        else:
            expense.status = ExpenseStatus.PARTIALLY_PAID

        # Keep the payment and status change pending until the response is
        # built. A failed insert or follow-up read must not look like a save.
        db.flush()
        db.refresh(payment)
        result = ExpenseService.payment_out(payment)
        db.commit()
        return result

    @staticmethod
    def payment_out(payment: ExpensePayment) -> ExpensePaymentOut:
        return ExpensePaymentOut(
            id=payment.id,
            expense_id=payment.expense_id,
            amount=f"{payment.amount:.2f}",
            paid_date=payment.paid_date,
            payment_method=payment.payment_method,
            reference_number=payment.reference_number,
            created_at=payment.created_at,
        )

    @staticmethod
    def list_expense_payments(
        db: Session,
        user_id: UUID,
        expense_id: UUID,
    ) -> List[ExpensePaymentOut]:
        """List all payments recorded for an expense."""
        expense = ExpenseService.get_expense_or_404(db, user_id, expense_id)

        payments = db.execute(
            select(ExpensePayment)
            .where(ExpensePayment.expense_id == expense.id)
            .order_by(ExpensePayment.paid_date.desc(), ExpensePayment.created_at.desc())
        ).scalars().all()

        return [
            ExpensePaymentOut(
                id=p.id,
                expense_id=p.expense_id,
                amount=f"{p.amount:.2f}",
                paid_date=p.paid_date,
                payment_method=p.payment_method,
                reference_number=p.reference_number,
                created_at=p.created_at,
            )
            for p in payments
        ]

