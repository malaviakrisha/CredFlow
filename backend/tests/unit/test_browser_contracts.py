"""Browser/API contracts verified with metadata-only synthetic fixtures."""

from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.deps import get_db
from app.core.config import Settings
from app.main import app
from app.schemas.client import ClientCreate, ClientUpdate
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.services.client_service import ClientService
from app.services.project_service import ProjectService


def test_environment_specific_browser_configuration():
    dev = Settings(_env_file=None, APP_ENV="development", COOKIE_SECURE=False, CORS_ALLOWED_ORIGINS="")
    assert "http://localhost:5173" in dev.cors_allowed_origins
    prod_options = {
        "APP_ENV": "production",
        "SECRET_KEY": "local-test-only-with-enough-length-no-live-value",
        "COOKIE_SECURE": True,
    }
    prod = Settings(
        _env_file=None,
        CORS_ALLOWED_ORIGINS="https://app.example.com, https://demo.example.com/",
        **prod_options,
    )
    assert prod.cors_allowed_origins == ["https://app.example.com", "https://demo.example.com"]
    assert Settings(_env_file=None, CORS_ALLOWED_ORIGINS="", **prod_options).cors_allowed_origins == []
    with pytest.raises(ValidationError, match="exact browser origins"):
        Settings(_env_file=None, CORS_ALLOWED_ORIGINS="*", **prod_options)
    with pytest.raises(ValidationError, match="SameSite=None"):
        Settings(_env_file=None, APP_ENV="development", COOKIE_SAMESITE="none", COOKIE_SECURE=False)


def test_validation_response_does_not_echo_submitted_inputs():
    app.dependency_overrides[get_db] = lambda: None
    try:
        with TestClient(app) as browser:
            response = browser.post("/api/v1/auth/register", json={
                "email": "synthetic-invalid-email",
                "password": "unused-fixture",
                "full_name": "Synthetic User",
            })
        assert response.status_code == 422
        detail = response.json()["error"]["details"][0]
        assert detail["loc"][-1] == "email"
        assert "input" not in detail and "ctx" not in detail
        assert "unused-fixture" not in response.text
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_client_contact_fields_can_be_saved_and_explicitly_cleared(monkeypatch):
    payload = ClientCreate(name=" Synthetic ", email=" contact@example.com ", phone=" ")
    assert payload.name == "Synthetic"
    assert str(payload.email) == "contact@example.com"
    assert payload.phone is None
    with pytest.raises(ValidationError):
        ClientCreate(name="   ")
    row = SimpleNamespace(email="old@example.com", phone="123", billing_address="old")
    db = SimpleNamespace(commit=lambda: None, refresh=lambda _: None)
    monkeypatch.setattr(ClientService, "get_client_or_404", lambda *_: row)
    ClientService.update_client(db, uuid4(), uuid4(), ClientUpdate(email="  ", phone="456"))
    assert (row.email, row.phone, row.billing_address) == (None, "456", "old")


def test_project_optional_dates_and_estimate_validation():
    new = ProjectCreate(
        client_id=uuid4(), name="Project", start_date="", end_date="2026-03-07",
        estimated_remaining_costs="40.10",
    )
    assert new.start_date is None
    assert str(new.estimated_remaining_costs) == "40.10"
    with pytest.raises(ValidationError, match="End date"):
        ProjectCreate(client_id=uuid4(), name="Project", start_date="2026-03-08", end_date="2026-03-07")
    with pytest.raises(ValidationError):
        ProjectUpdate(estimated_remaining_costs="0.004")
    with pytest.raises(ValidationError):
        ProjectUpdate(client_id=uuid4())


def test_project_update_checks_new_date_against_unchanged_date(monkeypatch):
    row = SimpleNamespace(start_date=date(2026, 3, 1), end_date=date(2026, 3, 7))
    committed = []
    db = SimpleNamespace(commit=lambda: committed.append(True), refresh=lambda _: None)
    monkeypatch.setattr(ProjectService, "get_project_or_404", lambda *_: row)
    with pytest.raises(HTTPException, match="End date"):
        ProjectService.update_project(db, uuid4(), uuid4(), ProjectUpdate(start_date="2026-03-08"))
    assert row.start_date == date(2026, 3, 1)
    assert not committed
    ProjectService.update_project(db, uuid4(), uuid4(), ProjectUpdate(end_date=None))
    assert row.end_date is None
    assert committed == [True]


def test_grouped_client_totals_remain_reconciled_for_100_invoices():
    from decimal import Decimal

    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import Session

    from app.models.base import Base
    from app.models.client import Client
    from app.models.expense import Expense, ExpenseAllocation, ExpensePayment
    from app.models.invoice import Invoice, InvoiceStatus
    from app.models.payment import Payment, PaymentAllocation
    from app.models.project import Project
    from app.models.user import User
    from app.services.invoice_service import InvoiceService

    engine = create_engine("sqlite://")
    tables = [User, Client, Project, Invoice, Payment, PaymentAllocation,
              Expense, ExpenseAllocation, ExpensePayment]
    try:
        Base.metadata.create_all(engine, tables=[model.__table__ for model in tables])
        with Session(engine, expire_on_commit=False) as db:
            user = User(email="local-fixture@example.com", full_name="Local Fixture",
                        password_hash="not-used-in-this-test", default_currency="INR")
            db.add(user)
            db.flush()
            entries = []
            for client_index in range(10):
                client = Client(user_id=user.id, name=f"Fixture {client_index}")
                db.add(client)
                db.flush()
                project = Project(user_id=user.id, client_id=client.id,
                                  name=f"Project {client_index}", currency="INR")
                db.add(project)
                db.flush()
                for invoice_index in range(10):
                    entries.append(Invoice(
                        user_id=user.id, client_id=client.id, project_id=project.id,
                        invoice_number=f"Local-{client_index}-{invoice_index}",
                        issue_date=date(2026, 2, 1), due_date=date(2026, 3, 1),
                        subtotal=Decimal("10.00"), total_amount=Decimal("10.00"),
                        status=InvoiceStatus.ISSUED, currency="INR",
                    ))
            db.add_all(entries)
            db.commit()

            statements = []
            def count_selects(_conn, _cursor, stmt, _params, _ctx, _many):
                if stmt.lstrip().upper().startswith("SELECT"):
                    statements.append(stmt)

            event.listen(engine, "before_cursor_execute", count_selects)
            clients = ClientService.list_clients(db, user.id)
            assert len(clients) == 10
            assert len(statements) <= 8
            assert {row.outstanding_balance for row in clients} == {"100.00"}
            assert {row.currency for row in clients} == {"INR"}

            statements.clear()
            invoices = InvoiceService.list_invoices(db, user.id)
            assert len(invoices) == 100
            assert len(statements) <= 2
            assert sum(Decimal(row.amount_due) for row in invoices) == sum(
                Decimal(row.outstanding_balance) for row in clients
            ) == Decimal("1000.00")
    finally:
        engine.dispose()
