"""User entity model."""

from typing import TYPE_CHECKING, List
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.client import Client
    from app.models.project import Project
    from app.models.invoice import Invoice
    from app.models.payment import Payment
    from app.models.expense import Expense
    from app.models.document import Document
    from app.models.forecast import Forecast
    from app.models.audit import AuditEvent


class User(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    default_currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)

    # Relationships
    clients: Mapped[List["Client"]] = relationship("Client", back_populates="user")
    projects: Mapped[List["Project"]] = relationship("Project", back_populates="user")
    invoices: Mapped[List["Invoice"]] = relationship("Invoice", back_populates="user")
    payments: Mapped[List["Payment"]] = relationship("Payment", back_populates="user")
    expenses: Mapped[List["Expense"]] = relationship("Expense", back_populates="user")
    documents: Mapped[List["Document"]] = relationship("Document", back_populates="user")
    forecasts: Mapped[List["Forecast"]] = relationship("Forecast", back_populates="user")
    audit_events: Mapped[List["AuditEvent"]] = relationship("AuditEvent", back_populates="user")

