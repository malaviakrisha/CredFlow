"""Payment management endpoints."""

from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, enforce_ownership
from app.models.user import User
from app.schemas.payment import PaymentCreate, PaymentOut, PaymentDetailOut
from app.services.payment_service import PaymentService

router = APIRouter()


@router.post(
    "",
    response_model=PaymentDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record an incoming payment with atomic invoice allocations",
)
def create_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaymentDetailOut:
    """Record an incoming payment from a client and optionally allocate across invoices with idempotency protection."""
    payment = PaymentService.create_payment(db, current_user.id, data)
    return PaymentService.get_payment_detail(db, current_user.id, payment.id)


@router.get(
    "",
    response_model=List[PaymentOut],
    status_code=status.HTTP_200_OK,
    summary="List all recorded incoming payments",
)
def list_payments(
    client_id: Optional[UUID] = Query(None, description="Filter by client UUID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[PaymentOut]:
    """List payments owned by current user."""
    return PaymentService.list_payments(db, current_user.id, client_id=client_id)


@router.get(
    "/{payment_id}",
    response_model=PaymentDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Get payment details and invoice allocations",
)
def get_payment(
    payment_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaymentDetailOut:
    """Fetch payment details and allocation breakdown. Enforces ownership."""
    payment = PaymentService.get_payment_or_404(db, current_user.id, payment_id)
    enforce_ownership(payment.user_id, current_user)
    return PaymentService.get_payment_detail(db, current_user.id, payment_id)


@router.post(
    "/{payment_id}/reverse",
    response_model=PaymentDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Reverse a payment transaction",
)
def reverse_payment(
    payment_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaymentDetailOut:
    """Atomically reverse payment and restore invoice outstanding balances."""
    payment = PaymentService.get_payment_or_404(db, current_user.id, payment_id)
    enforce_ownership(payment.user_id, current_user)
    PaymentService.reverse_payment(db, current_user.id, payment_id)
    return PaymentService.get_payment_detail(db, current_user.id, payment_id)

