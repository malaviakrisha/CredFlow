"""Invoice management endpoints."""

from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, enforce_ownership
from app.models.user import User
from app.models.invoice import InvoiceStatus
from app.schemas.invoice import InvoiceCreate, InvoiceUpdate, InvoiceOut, InvoiceDetailOut
from app.services.invoice_service import InvoiceService

router = APIRouter()


@router.post(
    "",
    response_model=InvoiceDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an invoice with line items",
)
def create_invoice(
    data: InvoiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InvoiceDetailOut:
    """Create invoice with line items. Calculates subtotal, tax, and totals with Decimal precision."""
    invoice = InvoiceService.create_invoice(db, current_user.id, data)
    return InvoiceService.get_invoice_detail(db, current_user.id, invoice.id)


@router.get(
    "",
    response_model=List[InvoiceOut],
    status_code=status.HTTP_200_OK,
    summary="List invoices with dynamic derived status",
)
def list_invoices(
    project_id: Optional[UUID] = Query(None, description="Filter by project UUID"),
    client_id: Optional[UUID] = Query(None, description="Filter by client UUID"),
    status: Optional[InvoiceStatus] = Query(None, description="Filter by database status"),
    derived_status: Optional[str] = Query(None, description="Filter by derived status (PAID, PARTIALLY_PAID, OVERDUE, ISSUED)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[InvoiceOut]:
    """Retrieve all invoices owned by current user with payment-derived statuses."""
    return InvoiceService.list_invoices(
        db,
        current_user.id,
        project_id=project_id,
        client_id=client_id,
        status_filter=status,
        derived_status_filter=derived_status,
    )


@router.get(
    "/{invoice_id}",
    response_model=InvoiceDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Get invoice detail with line items and payment allocations",
)
def get_invoice(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InvoiceDetailOut:
    """Fetch invoice detail with line items and allocation breakdown. Enforces ownership."""
    invoice = InvoiceService.get_invoice_or_404(db, current_user.id, invoice_id)
    enforce_ownership(invoice.user_id, current_user)
    return InvoiceService.get_invoice_detail(db, current_user.id, invoice_id)


@router.patch(
    "/{invoice_id}",
    response_model=InvoiceDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Update invoice metadata or status",
)
def update_invoice(
    invoice_id: UUID,
    data: InvoiceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InvoiceDetailOut:
    """Update invoice notes, due_date, or status (disputed, cancelled, etc.)."""
    invoice = InvoiceService.get_invoice_or_404(db, current_user.id, invoice_id)
    enforce_ownership(invoice.user_id, current_user)
    InvoiceService.update_invoice(db, current_user.id, invoice_id, data)
    return InvoiceService.get_invoice_detail(db, current_user.id, invoice_id)

