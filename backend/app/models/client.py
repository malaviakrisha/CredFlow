"""Client entity model."""

import uuid
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import String, Text, Boolean, ForeignKey, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.project import Project
    from app.models.invoice import Invoice
    from app.models.payment import Payment


class Client(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "clients"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    billing_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="clients")
    projects: Mapped[List["Project"]] = relationship("Project", back_populates="client")
    invoices: Mapped[List["Invoice"]] = relationship("Invoice", back_populates="client")
    payments: Mapped[List["Payment"]] = relationship("Payment", back_populates="client")

    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_user_client_name"),
        Index("idx_clients_archived", "user_id", "is_archived"),
    )

