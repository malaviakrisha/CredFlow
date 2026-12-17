"""Project management endpoints."""

from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, enforce_ownership
from app.models.user import User
from app.models.project import ProjectStatus
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectOut, ProjectDetailOut
from app.services.project_service import ProjectService

router = APIRouter()


@router.post(
    "",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new project",
)
def create_project(
    data: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectOut:
    """Create project linked to an owned client with agreed contract value."""
    project = ProjectService.create_project(db, current_user.id, data)
    # Fetch with client name for consistent response format
    detail = ProjectService.get_project_detail(db, current_user.id, project.id)
    return ProjectOut.model_validate(detail)


@router.get(
    "",
    response_model=List[ProjectOut],
    status_code=status.HTTP_200_OK,
    summary="List projects with client name and status filtering",
)
def list_projects(
    client_id: Optional[UUID] = Query(None, description="Filter by client UUID"),
    status: Optional[ProjectStatus] = Query(None, description="Filter by project status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[ProjectOut]:
    """List projects owned by the authenticated freelancer."""
    return ProjectService.list_projects(
        db,
        current_user.id,
        client_id=client_id,
        status_filter=status,
    )


@router.get(
    "/{project_id}",
    response_model=ProjectDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Get detailed project overview with profitability metrics",
)
def get_project(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectDetailOut:
    """Fetch project details and complete financial breakdown. Enforces tenant isolation."""
    project = ProjectService.get_project_or_404(db, current_user.id, project_id)
    enforce_ownership(project.user_id, current_user)
    return ProjectService.get_project_detail(db, current_user.id, project_id)


@router.patch(
    "/{project_id}",
    response_model=ProjectOut,
    status_code=status.HTTP_200_OK,
    summary="Update project details or status",
)
def update_project(
    project_id: UUID,
    data: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectOut:
    """Update project metadata, contract value, or state (e.g. active -> completed)."""
    project = ProjectService.get_project_or_404(db, current_user.id, project_id)
    enforce_ownership(project.user_id, current_user)
    ProjectService.update_project(db, current_user.id, project_id, data)
    detail = ProjectService.get_project_detail(db, current_user.id, project_id)
    return ProjectOut.model_validate(detail)


@router.get(
    "/{project_id}/profitability",
    response_model=ProjectDetailOut,
    status_code=status.HTTP_200_OK,
    summary="Get project profitability snapshot",
)
def get_profitability(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectDetailOut:
    """Convenience alias for financial calculation engine integration."""
    project = ProjectService.get_project_or_404(db, current_user.id, project_id)
    enforce_ownership(project.user_id, current_user)
    return ProjectService.get_project_detail(db, current_user.id, project_id)

