"""Expense management endpoints."""

from datetime import date
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, enforce_ownership
from app.models.user import User
from app.models.expense import ExpenseCategory, ExpenseStatus
from app.schemas.expense import (
    ExpenseAllocationUpdate,
    ExpenseCreate,
    ExpenseDetailOut,
    ExpenseOut,
    ExpensePaymentCreate,
    ExpensePaymentOut,
    ExpenseUpdate,
)
from app.schemas.common import MessageResponse
from app.services.expense_service import ExpenseService

router = APIRouter()


@router.post(
    "",
    response_model=ExpenseDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a business expense with optional project split allocations",
)
def create_expense(
    data: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExpenseDetailOut:
    """Create a new business expense. Validates that project allocations do not exceed total amount."""
    return ExpenseService.create_expense(db, current_user.id, data)


@router.get(
    "",
    response_model=List[ExpenseOut],
    status_code=status.HTTP_200_OK,
    summary="List expenses with filtering",
)
def list_expenses(
    category: Optional[ExpenseCategory] = Query(None, description="Filter by expense category"),
    status: Optional[ExpenseStatus] = Query(None, description="Filter by database status"),
    project_id: Optional[UUID] = Query(None, description="Filter by allocated project UUID"),
    start_date: Optional[date] = Query(None, description="Filter by incurred date from"),
    end_date: Optional[date] = Query(None, description="Filter by incurred date to"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[ExpenseOut]:
    """Retrieve all expenses owned by current user with optional category, project, and date filters."""
    return ExpenseService.list_expenses(
        db,
        current_user.id,
        category=category,
        status_filter=status,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/{expense_id}",
    response_model=ExpenseDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Get expense detail with project allocations and payments",
)
def get_expense(
    expense_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExpenseDetailOut:
    """Fetch expense detail with project cost allocations and cash outflow history."""
    expense = ExpenseService.get_expense_or_404(db, current_user.id, expense_id)
    enforce_ownership(expense.user_id, current_user)
    return ExpenseService.get_expense_detail(db, current_user.id, expense.id)


@router.patch(
    "/{expense_id}",
    response_model=ExpenseDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Update expense metadata",
)
def update_expense(
    expense_id: UUID,
    data: ExpenseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExpenseDetailOut:
    """Update mutable fields of an expense."""
    expense = ExpenseService.get_expense_or_404(db, current_user.id, expense_id)
    enforce_ownership(expense.user_id, current_user)
    return ExpenseService.update_expense(db, current_user.id, expense.id, data)


@router.delete(
    "/{expense_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Soft-cancel an expense",
)
def delete_expense(
    expense_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """Soft-cancel an expense by setting its status to CANCELLED."""
    expense = ExpenseService.get_expense_or_404(db, current_user.id, expense_id)
    enforce_ownership(expense.user_id, current_user)
    ExpenseService.delete_expense(db, current_user.id, expense.id)
    return MessageResponse(message="Expense successfully cancelled.")


@router.put(
    "/{expense_id}/allocations",
    response_model=ExpenseDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Set or replace project cost allocations for an expense",
)
def set_expense_allocations(
    expense_id: UUID,
    data: ExpenseAllocationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExpenseDetailOut:
    """Atomically set or replace project allocations for an existing expense."""
    expense = ExpenseService.get_expense_or_404(db, current_user.id, expense_id)
    enforce_ownership(expense.user_id, current_user)
    return ExpenseService.set_allocations(db, current_user.id, expense.id, data.allocations)


@router.post(
    "/{expense_id}/payments",
    response_model=ExpensePaymentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record an outgoing cash payment for an expense",
)
def create_expense_payment(
    expense_id: UUID,
    data: ExpensePaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ExpensePaymentOut:
    """Record an outgoing cash payment disbursed to a vendor or subcontractor."""
    expense = ExpenseService.get_expense_or_404(db, current_user.id, expense_id)
    enforce_ownership(expense.user_id, current_user)
    return ExpenseService.create_expense_payment(db, current_user.id, expense.id, data)


@router.get(
    "/{expense_id}/payments",
    response_model=List[ExpensePaymentOut],
    status_code=status.HTTP_200_OK,
    summary="List all outgoing payments for an expense",
)
def list_expense_payments(
    expense_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[ExpensePaymentOut]:
    """Retrieve all cash disbursements recorded for this expense."""
    expense = ExpenseService.get_expense_or_404(db, current_user.id, expense_id)
    enforce_ownership(expense.user_id, current_user)
    return ExpenseService.list_expense_payments(db, current_user.id, expense.id)

