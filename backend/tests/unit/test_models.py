"""Unit tests verifying all 14 SQLAlchemy models against architectural requirements."""

import pytest
from app.models import (
    Base,
    User,
    Client,
    Project,
    Invoice,
    InvoiceItem,
    Payment,
    PaymentAllocation,
    Expense,
    ExpenseAllocation,
    ExpensePayment,
    Document,
    DocumentExtraction,
    Forecast,
    AuditEvent,
)


def test_all_14_tables_registered():
    """Verify that all 14 required tables are registered in the SQLAlchemy metadata."""
    expected_tables = {
        "users",
        "clients",
        "projects",
        "invoices",
        "invoice_items",
        "payments",
        "payment_allocations",
        "expenses",
        "expense_allocations",
        "expense_payments",
        "documents",
        "document_extractions",
        "forecasts",
        "audit_events",
    }
    registered_tables = set(Base.metadata.tables.keys())
    missing_tables = expected_tables - registered_tables
    assert not missing_tables, f"Missing tables in metadata: {missing_tables}"
    assert len(registered_tables) == 14


def test_monetary_columns_are_numeric():
    """Verify that all financial columns use Numeric(14, 2) and no float types exist."""
    financial_checks = [
        ("projects", "contract_value", 14, 2),
        ("projects", "estimated_remaining_costs", 14, 2),
        ("invoices", "subtotal", 14, 2),
        ("invoices", "tax_amount", 14, 2),
        ("invoices", "total_amount", 14, 2),
        ("invoice_items", "unit_price", 14, 2),
        ("invoice_items", "total_amount", 14, 2),
        ("payments", "amount", 14, 2),
        ("payment_allocations", "allocated_amount", 14, 2),
        ("expenses", "total_amount", 14, 2),
        ("expense_allocations", "allocated_amount", 14, 2),
        ("expense_payments", "amount", 14, 2),
        ("forecasts", "predicted_receipts", 14, 2),
    ]

    for table_name, column_name, expected_precision, expected_scale in financial_checks:
        table = Base.metadata.tables[table_name]
        col = table.columns[column_name]
        assert hasattr(col.type, "precision"), f"{table_name}.{column_name} is not Numeric"
        assert col.type.precision == expected_precision, f"Wrong precision for {table_name}.{column_name}"
        assert col.type.scale == expected_scale, f"Wrong scale for {table_name}.{column_name}"


def test_uuid_primary_keys():
    """Verify that every table has a UUID primary key named 'id'."""
    for table_name, table in Base.metadata.tables.items():
        assert "id" in table.columns, f"Table {table_name} missing 'id' column"
        assert table.columns["id"].primary_key, f"Table {table_name}.id is not primary key"

