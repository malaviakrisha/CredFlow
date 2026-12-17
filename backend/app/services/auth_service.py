"""Authentication service handling registration, password verification, and user lookup."""

from uuid import UUID
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import select
from fastapi import HTTPException, status
from app.models.user import User
from app.schemas.auth import UserRegister, UserLogin
from app.core.security import hash_password, verify_password


class AuthService:
    @staticmethod
    def register_user(db: Session, data: UserRegister) -> User:
        """Register a new user with normalized email and Argon2id password hash."""
        # Check if email is already registered
        existing = db.execute(select(User).where(User.email == data.email)).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email address already exists.",
            )

        new_user = User(
            email=data.email,
            password_hash=hash_password(data.password),
            full_name=data.full_name,
            default_currency=data.default_currency,
        )
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return new_user

    @staticmethod
    def authenticate_user(db: Session, data: UserLogin) -> User:
        """Authenticate user with email and password."""
        user = db.execute(select(User).where(User.email == data.email)).scalar_one_or_none()
        if not user or not verify_password(data.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        return user

    @staticmethod
    def get_user_by_id(db: Session, user_id: UUID) -> Optional[User]:
        """Fetch user by primary key UUID."""
        return db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()

