"""Master API v1 router consolidating all domain route handlers."""

from fastapi import APIRouter
from app.api.v1 import auth, clients, projects, invoices, payments, expenses, analytics, documents

api_router = APIRouter()

# Authentication & Profile
api_router.include_router(
    auth.router,
    prefix="/auth",
    tags=["Authentication"],
)

# Client Management
api_router.include_router(
    clients.router,
    prefix="/clients",
    tags=["Clients"],
)

# Project Management & Profitability
api_router.include_router(
    projects.router,
    prefix="/projects",
    tags=["Projects"],
)

# Invoicing Management
api_router.include_router(
    invoices.router,
    prefix="/invoices",
    tags=["Invoices"],
)

# Payments & Multi-Invoice Allocation
api_router.include_router(
    payments.router,
    prefix="/payments",
    tags=["Payments"],
)

# Expenses & Cost Allocation
api_router.include_router(
    expenses.router,
    prefix="/expenses",
    tags=["Expenses"],
)

# Financial Analytics & Reporting
api_router.include_router(
    analytics.router,
    prefix="/analytics",
    tags=["Analytics"],
)

# Document Processing & OCR
api_router.include_router(
    documents.router,
    prefix="/documents",
    tags=["Documents"],
)

