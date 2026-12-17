"""Authentication endpoints: Register, Login, Logout, and Current User profile."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.core.security import create_session_token, set_session_cookie, delete_session_cookie
from app.models.user import User
from app.schemas.auth import UserRegister, UserLogin, UserOut, AuthResponse
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService

router = APIRouter()


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new freelancer account",
)
def register(
    data: UserRegister,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """Register a new user, automatically issue a signed session token, and set HttpOnly cookie."""
    user = AuthService.register_user(db, data)
    session_token = create_session_token(user.id)
    set_session_cookie(response, session_token)
    return AuthResponse(
        user=UserOut.model_validate(user),
        message="Registration successful. Welcome to CredFlow!",
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Log in with email and password",
)
def login(
    data: UserLogin,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    """Authenticate user credentials, issue a signed session token, and attach HttpOnly cookie."""
    user = AuthService.authenticate_user(db, data)
    session_token = create_session_token(user.id)
    set_session_cookie(response, session_token)
    return AuthResponse(
        user=UserOut.model_validate(user),
        message="Login successful.",
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Log out and clear session cookie",
)
def logout(response: Response) -> MessageResponse:
    """Revoke user session by clearing the HttpOnly session cookie."""
    delete_session_cookie(response)
    return MessageResponse(
        message="Successfully logged out.",
        success=True,
    )


@router.get(
    "/me",
    response_model=UserOut,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user profile",
)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    """Return the profile of the currently authenticated freelancer."""
    return UserOut.model_validate(current_user)

