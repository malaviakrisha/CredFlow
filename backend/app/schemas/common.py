"""Common schemas: error envelopes, message responses, and decimal serialization."""

from decimal import Decimal
from typing import Any, Dict, Generic, Optional, TypeVar
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


def serialize_decimal(val: Decimal) -> str:
    """Format Decimal to two-decimal string to avoid JS floating-point corruption."""
    return f"{val:.2f}"


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class MessageResponse(BaseModel):
    message: str
    success: bool = True


class DataResponse(BaseModel, Generic[T]):
    data: T
    model_config = ConfigDict(from_attributes=True)

