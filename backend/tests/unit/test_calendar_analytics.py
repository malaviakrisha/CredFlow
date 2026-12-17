"""Isolated analytics regressions. Never imports the configured DB or the app factory."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.models import (
    Base, Client, Expense, ExpenseAllocation, ExpensePayment, ExpenseStatus, Forecast,
    Invoice, InvoiceStatus, Payment, PaymentAllocation, Project, User,
)
from app.services.cash_history import read_cash_flow
from app.services.forecast_service import ForecastService


@pytest.fixture
def data():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[model.__table__ for model in (
            User, Client, Project, Invoice, Payment, PaymentAllocation, Expense,
            ExpenseAllocation, ExpensePayment, Forecast,
        )],
    )
    with Session(engine) as session:
        yield session, engine
    engine.dispose()


def workspace(db, email="demo@example.test"):
    user = User(email=email, password_hash="test-fixture-only", full_name="Synthetic User")
    db.add(user)
    db.flush()
    return user


def client(db, user, name):
    client = Client(user_id=user.id, name=name)
    db.add(client)
    db.flush()
    return client


def receipt(db, user, payer, when, amount, currency="INR", *, reversed_=False):
    payment = Payment(
        user_id=user.id, client_id=payer.id, payment_date=when,
        amount=Decimal(amount), currency=currency, is_reversed=reversed_,
    )
    db.add(payment)
    db.flush()
    return payment


def expense(db, user, when, amount, status=ExpenseStatus.INCURRED):
    cost = Expense(
        user_id=user.id, currency="INR", vendor_name="Fictional Vendor",
        total_amount=Decimal(amount), incurred_date=when, status=status,
    )
    db.add(cost)
    db.flush()
    return cost


def project(db, user, payer, name, value):
    result = Project(user_id=user.id, client_id=payer.id, name=name, contract_value=Decimal(value))
    db.add(result)
    db.flush()
    return result


def invoice(db, user, payer, job, no, state, due):
    result = Invoice(
        user_id=user.id, client_id=payer.id, project_id=job.id,
        invoice_number=no, status=state, issue_date=date(2026, 1, 1), due_date=due,
        subtotal=Decimal("100"), total_amount=Decimal("100"),
    )
    db.add(result)
    db.flush()
    return result


def test_cash_flow_uses_six_calendar_months_with_correct_date_currency_and_sign(data):
    db, _ = data
    user = workspace(db)
    payer = client(db, user, "Client One")
    other_user = workspace(db, "another@example.test")
    other_client = client(db, other_user, "Other workspace")
    receipt(db, user, payer, date(2025, 9, 30), "1000")
    receipt(db, user, payer, date(2025, 10, 1), "100")
    receipt(db, user, payer, date(2026, 1, 9), "700", reversed_=True)
    receipt(db, user, payer, date(2026, 2, 9), "300", currency="USD")
    receipt(db, other_user, other_client, date(2026, 2, 9), "300")
    receipt(db, user, payer, date(2026, 3, 16), "900")
    cost = expense(db, user, date(2025, 9, 1), "40", ExpenseStatus.CANCELLED)
    db.add(ExpensePayment(expense_id=cost.id, paid_date=date(2026, 3, 15), amount=Decimal("40")))
    db.flush()

    result = read_cash_flow(db, user.id, reference_date=date(2026, 3, 15))
    assert [row.period for row in result.entries] == [
        "2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03",
    ]
    assert [row.net_flow for row in result.entries] == ["100.00", "0.00", "0.00", "0.00", "0.00", "-40.00"]
    assert [row.is_partial for row in result.entries] == [False] * 5 + [True]
    assert (result.total_cash_received, result.total_costs_paid, result.net_cash_flow) == (
        "100.00", "40.00", "60.00",
    )
    assert result.period_start == date(2025, 10, 1)
    assert result.as_of_date == date(2026, 3, 15)


def test_cash_flow_no_activity_includes_zero_buckets_and_completed_leap_february(data):
    db, _ = data
    user = workspace(db)
    result = read_cash_flow(db, user.id, reference_date=date(2028, 2, 29))
    assert len(result.entries) == 6
    assert all(row.net_flow == "0.00" and not row.is_partial for row in result.entries)


def test_forecast_completed_months_are_read_only_and_do_not_look_ahead(data):
    db, engine = data
    user = workspace(db)
    payer = client(db, user, "Client One")
    for month, amount in ((1, "1000"), (3, "3000"), (5, "2000"), (6, "5000"), (7, "9000")):
        receipt(db, user, payer, date(2026, month, 3), amount)
    receipt(db, user, payer, date(2026, 4, 3), "999", reversed_=True)
    receipt(db, user, payer, date(2026, 4, 3), "999", currency="USD")
    statement_types = []
    def track(_conn, _cursor, stmt, *args):
        statement_types.append(stmt.lstrip().split()[0].upper())
    event.listen(engine, "before_cursor_execute", track)
    try:
        first = ForecastService.generate_baseline_forecast(db, user.id, date(2026, 6, 15))
        second = ForecastService.generate_baseline_forecast(db, user.id, date(2026, 6, 15))
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert first == second
    assert set(statement_types) == {"SELECT"}
    assert first.target_period == "2026-07"
    assert first.predicted_receipts == "1666.67"
    assert [(row.period, row.amount) for row in first.monthly_history] == [
        ("2026-03", "3000.00"), ("2026-04", "0.00"), ("2026-05", "2000.00"),
    ]


def test_forecast_cold_start_separates_unknown_months_and_rolls_over_year(data):
    db, _ = data
    user = workspace(db)
    payer = client(db, user, "Client One")
    receipt(db, user, payer, date(2026, 10, 10), "100")
    receipt(db, user, payer, date(2026, 12, 10), "700")
    result = ForecastService.generate_baseline_forecast(db, user.id, date(2026, 12, 18))
    assert result.target_period == "2027-01"
    assert result.predicted_receipts is None and not result.has_sufficient_data
    assert result.required_periods == ["2026-09", "2026-10", "2026-11"]
    assert [(row.period, row.amount) for row in result.monthly_history] == [("2026-10", "100.00"), ("2026-11", "0.00")]


def test_forecast_variability_rounds_once_at_the_end():
    prediction, low, high = ForecastService.calculate_3_month_moving_average(
        [Decimal(0), Decimal(0), Decimal("0.07")]
    )
    assert (prediction, low, high) == (Decimal("0.02"), Decimal("0.00"), Decimal("0.06"))


@pytest.mark.parametrize("a,b,expected", [("60","40",None), ("70","30","70.00%")])
def test_insight_concentration_counts_unallocated_cash_with_a_strict_threshold(data, a, b, expected):
    db, _ = data
    user = workspace(db)
    one = client(db, user, "Client One")
    two = client(db, user, "Client Two")
    receipt(db, user, one, date(2026, 1, 1), a)
    receipt(db, user, two, date(2026, 1, 1), b)
    receipt(db, user, two, date(2026, 1, 3), "100")
    result = ForecastService.generate_rule_based_insights(db, user.id, date(2026, 1, 2))
    matches = [row.metric_value for row in result.insights if row.category == "client_concentration"]
    assert matches == ([expected] if expected is not None else [])


def test_insight_aging_and_raw_project_margin_use_core_ledger(data):
    db, _ = data
    user = workspace(db)
    payer = client(db, user, "Client One")
    exact = project(db, user, payer, "At threshold", "10000")
    near = project(db, user, payer, "Below threshold", "10000")
    project(db, user, payer, "Zero contract", "0")
    for job, total in ((exact, "8000.00"), (near, "8000.01")):
        bill = expense(db, user, date(2026, 1, 5), total)
        db.add(ExpenseAllocation(expense_id=bill.id, project_id=job.id, allocated_amount=Decimal(total)))
    for state in (InvoiceStatus.CANCELLED, InvoiceStatus.DRAFT, InvoiceStatus.DISPUTED, InvoiceStatus.WRITTEN_OFF):
        invoice(db, user, payer, exact, state.value, state, date(2026, 1, 4))
    issued = invoice(db, user, payer, exact, "Issued", InvoiceStatus.ISSUED, date(2026, 1, 5))
    invoice(db, user, payer, exact, "Due Today", InvoiceStatus.ISSUED, date(2026, 1, 10))
    previous = receipt(db, user, payer, date(2026, 1, 6), "100", reversed_=True)
    db.add(PaymentAllocation(invoice_id=issued.id, payment_id=previous.id, allocated_amount=Decimal("100")))
    db.flush()

    results = ForecastService.generate_rule_based_insights(db, user.id, date(2026, 1, 10)).insights
    assert [row.entity_id for row in results if row.category == "overdue_invoices"] == [issued.id]
    assert [row.entity_id for row in results if row.category == "low_profit_margin"] == [near.id]
