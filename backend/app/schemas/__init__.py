"""Export Pydantic schemas."""

from app.schemas.auth import UserRegister, UserLogin, UserOut, AuthResponse
from app.schemas.client import ClientCreate, ClientUpdate, ClientOut, ClientListItem, ClientDetailOut
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectOut, ProjectDetailOut
from app.schemas.invoice import InvoiceCreate, InvoiceUpdate, InvoiceOut, InvoiceDetailOut, InvoiceItemCreate, InvoiceItemOut
from app.schemas.payment import PaymentCreate, PaymentOut, PaymentDetailOut, PaymentAllocationCreate, PaymentAllocationOut
from app.schemas.expense import (
    ExpenseCreate,
    ExpenseUpdate,
    ExpenseOut,
    ExpenseDetailOut,
    ExpenseAllocationCreate,
    ExpenseAllocationOut,
    ExpenseAllocationUpdate,
    ExpensePaymentCreate,
    ExpensePaymentOut,
)
from app.schemas.analytics import DashboardOverview, ProjectProfitabilityBreakdown, CashFlowSummary
from app.schemas.document import (
    DocumentOut,
    DocumentDetailOut,
    DocumentExtractionOut,
    DocumentConfirmRequest,
    DocumentConfirmResponse,
)
from app.schemas.common import ErrorDetail, ErrorResponse, MessageResponse, DataResponse, serialize_decimal

__all__ = [
    "UserRegister",
    "UserLogin",
    "UserOut",
    "AuthResponse",
    "ClientCreate",
    "ClientUpdate",
    "ClientOut",
    "ClientListItem",
    "ClientDetailOut",
    "ProjectCreate",
    "ProjectUpdate",
    "ProjectOut",
    "ProjectDetailOut",
    "InvoiceCreate",
    "InvoiceUpdate",
    "InvoiceOut",
    "InvoiceDetailOut",
    "InvoiceItemCreate",
    "InvoiceItemOut",
    "PaymentCreate",
    "PaymentOut",
    "PaymentDetailOut",
    "PaymentAllocationCreate",
    "PaymentAllocationOut",
    "ExpenseCreate",
    "ExpenseUpdate",
    "ExpenseOut",
    "ExpenseDetailOut",
    "ExpenseAllocationCreate",
    "ExpenseAllocationOut",
    "ExpenseAllocationUpdate",
    "ExpensePaymentCreate",
    "ExpensePaymentOut",
    "DashboardOverview",
    "ProjectProfitabilityBreakdown",
    "CashFlowSummary",
    "DocumentOut",
    "DocumentDetailOut",
    "DocumentExtractionOut",
    "DocumentConfirmRequest",
    "DocumentConfirmResponse",
    "ErrorDetail",
    "ErrorResponse",
    "MessageResponse",
    "DataResponse",
    "serialize_decimal",
]

