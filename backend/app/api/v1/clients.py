"""Client management endpoints."""

from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, enforce_ownership
from app.models.user import User
from app.schemas.client import ClientCreate, ClientUpdate, ClientOut, ClientListItem, ClientDetailOut
from app.schemas.common import MessageResponse
from app.services.client_service import ClientService

router = APIRouter()


@router.post(
    "",
    response_model=ClientOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new client",
)
def create_client(
    data: ClientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientOut:
    """Create a client belonging to the authenticated freelancer."""
    client = ClientService.create_client(db, current_user.id, data)
    return ClientOut.model_validate(client)


@router.get(
    "",
    response_model=List[ClientListItem],
    status_code=status.HTTP_200_OK,
    summary="List clients with financial balance rollups",
)
def list_clients(
    include_archived: bool = Query(False, description="Include soft-archived clients"),
    search: Optional[str] = Query(None, description="Search client by name"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[ClientListItem]:
    """Retrieve all clients owned by current user with total billed, received, and balance."""
    return ClientService.list_clients(
        db,
        current_user.id,
        include_archived=include_archived,
        search=search,
    )


@router.get(
    "/{client_id}",
    response_model=ClientDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Get detailed client profile and linked projects",
)
def get_client(
    client_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientDetailOut:
    """Fetch client detail with projects breakdown. Strictly enforces tenant ownership."""
    client = ClientService.get_client_or_404(db, current_user.id, client_id)
    enforce_ownership(client.user_id, current_user)
    return ClientService.get_client_detail(db, current_user.id, client_id)


@router.patch(
    "/{client_id}",
    response_model=ClientOut,
    status_code=status.HTTP_200_OK,
    summary="Update client details or soft-archive status",
)
def update_client(
    client_id: UUID,
    data: ClientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ClientOut:
    """Update client info or toggle archive state."""
    client = ClientService.get_client_or_404(db, current_user.id, client_id)
    enforce_ownership(client.user_id, current_user)
    updated = ClientService.update_client(db, current_user.id, client_id, data)
    return ClientOut.model_validate(updated)


@router.delete(
    "/{client_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Soft-archive a client (preserves financial records)",
)
def archive_client(
    client_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """Soft-archive client to preserve historical invoice and payment audit trails."""
    client = ClientService.get_client_or_404(db, current_user.id, client_id)
    enforce_ownership(client.user_id, current_user)
    ClientService.update_client(db, current_user.id, client_id, ClientUpdate(is_archived=True))
    return MessageResponse(message=f"Client '{client.name}' successfully archived.")

