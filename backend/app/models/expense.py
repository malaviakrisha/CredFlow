"""Expense, ExpenseAllocation, and ExpensePayment entity models."""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import String, Text, Numeric, Date, DateTime, Enum, ForeignKey, CheckConstraint, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDMixin, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.project import Project


class ExpenseCategory(str, enum.Enum):
    SUBCONTRACTOR = "subcontractor"
    SOFTWARE_LICENSE = "software_license"
    HOSTING_CLOUD = "hosting_cloud"
    EQUIPMENT = "equipment"
    MARKETING = "marketing"
    TRAVEL = "travel"
    OFFICE_SUPPLIES = "office_supplies"
    OTHER = "other"


class ExpenseStatus(str, enum.Enum):
    INCURRED = "incurred"
    PAID = "paid"
    PARTIALLY_PAID = "partially_paid"
    CANCELLED = "cancelled"


class Expense(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "expenses"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    vendor_name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[ExpenseCategory] = mapped_column(
        Enum(
            ExpenseCategory,
            name="expense_category",
            native_enum=True,
            values_callable=lambda x: [e.value for e in x],
        ),
        default=ExpenseCategory.OTHER,
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    incurred_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[ExpenseStatus] = mapped_column(
        Enum(
            ExpenseStatus,
            name="expense_status",
            native_enum=True,
            values_callable=lambda x: [e.value for e in x],
        ),
        default=ExpenseStatus.INCURRED,
        nullable=False,
    )

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="expenses")
    allocations: Mapped[List["ExpenseAllocation"]] = relationship(
        "ExpenseAllocation",
        back_populates="expense",
        cascade="all, delete-orphan",
    )
    payments: Mapped[List["ExpensePayment"]] = relationship(
        "ExpensePayment",
        back_populates="expense",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint("total_amount > 0", name="chk_expense_total_positive"),
    )


class ExpenseAllocation(Base, UUIDMixin):
    __tablename__ = "expense_allocations"

    expense_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("expenses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    expense: Mapped["Expense"] = relationship("Expense", back_populates="allocations")
    project: Mapped["Project"] = relationship("Project", back_populates="expense_allocations")

    __table_args__ = (
        UniqueConstraint("expense_id", "project_id", name="uq_expense_project"),
        CheckConstraint("allocated_amount > 0", name="chk_exp_allocated_positive"),
    )


class ExpensePayment(Base, UUIDMixin):
    __tablename__ = "expense_payments"

    expense_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("expenses.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    paid_date: Mapped[date] = mapped_column(Date, nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    payment_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reference_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationship
    expense: Mapped["Expense"] = relationship("Expense", back_populates="payments")

    __table_args__ = (
        CheckConstraint("amount > 0", name="chk_exp_paid_positive"),
        UniqueConstraint("expense_id", "idempotency_key", name="uq_expense_payment_idempotency"),
    )

