"""Forecast entity model."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional
from sqlalchemy import String, Integer, Numeric, DateTime, Boolean, ForeignKey, CheckConstraint, Index, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDMixin

if TYPE_CHECKING:
    from app.models.user import User


class Forecast(Base, UUIDMixin):
    __tablename__ = "forecasts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    target_period: Mapped[str] = mapped_column(String(7), nullable=False)  # e.g., '2026-11'
    predicted_receipts: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    confidence_interval_low: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    confidence_interval_high: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    method: Mapped[str] = mapped_column(String(50), default="moving_average_3", nullable=False)
    is_machine_learning: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    history_months_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationship
    user: Mapped["User"] = relationship("User", back_populates="forecasts")

    __table_args__ = (
        CheckConstraint("predicted_receipts >= 0", name="chk_predicted_positive"),
        Index("idx_forecasts_user_period", "user_id", "target_period"),
    )

