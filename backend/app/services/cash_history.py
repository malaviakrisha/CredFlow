"""Calendar-based cash reporting. Reads transaction dates, never obligation dates."""

from calendar import monthrange
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from app.models.expense import Expense, ExpensePayment
from app.models.payment import Payment
from app.schemas.analytics import CashFlowHistory, CashFlowMonth
from app.services.ledger import money, workspace_currency

ZERO = Decimal("0.00")


def period_start(anchor: date, offset: int = 0) -> date:
    """Move between Gregorian calendar months without approximating days."""
    year, month_index = divmod(anchor.year * 12 + anchor.month - 1 + offset, 12)
    return date(year, month_index + 1, 1)


def period_key(month: date) -> str:
    return f"{month.year:04d}-{month.month:02d}"


def _monthly_sum(db: Session, date_column, amount_column, statement, *filters):
    year = extract("year", date_column)
    month = extract("month", date_column)
    return {
        date(int(y), int(m), 1): Decimal(amount)
        for y, m, amount in db.execute(
            statement.with_only_columns(year, month, func.sum(amount_column))
            .where(*filters)
            .group_by(year, month)
        )
    }


def receipt_filters(user_id: UUID, currency: str, as_of: date):
    # A reversal corrects an invalid receipt rather than recording a dated refund.
    return (
        Payment.user_id == user_id,
        Payment.currency == currency,
        Payment.is_reversed.is_(False),
        Payment.payment_date <= as_of,
    )


def monthly_receipts(
    db: Session, user_id: UUID, currency: str, since: date, as_of: date
) -> dict[date, Decimal]:
    return _monthly_sum(
        db,
        Payment.payment_date,
        Payment.amount,
        select(Payment).select_from(Payment),
        *receipt_filters(user_id, currency, as_of),
        Payment.payment_date >= since,
    )


def read_cash_flow(
    db: Session, user_id: UUID, months: int = 6, reference_date: date | None = None
) -> CashFlowHistory:
    as_of = reference_date or date.today()
    currency = workspace_currency(db, user_id)
    first = period_start(as_of, 1 - months)
    received = monthly_receipts(db, user_id, currency, first, as_of)
    disbursed = _monthly_sum(
        db,
        ExpensePayment.paid_date,
        ExpensePayment.amount,
        select(ExpensePayment).select_from(ExpensePayment).join(Expense),
        Expense.user_id == user_id,
        Expense.currency == currency,
        ExpensePayment.paid_date >= first,
        ExpensePayment.paid_date <= as_of,
    )
    periods = [period_start(first, offset) for offset in range(months)]
    latest_is_partial = as_of.day < monthrange(as_of.year, as_of.month)[1]
    entries = []
    for month in periods:
        cash_in, cash_out = received.get(month, ZERO), disbursed.get(month, ZERO)
        entries.append(
            CashFlowMonth(
                period=period_key(month),
                cash_received=f"{money(cash_in):.2f}",
                costs_paid=f"{money(cash_out):.2f}",
                net_flow=f"{money(cash_in - cash_out):.2f}",
                is_partial=month == periods[-1] and latest_is_partial,
            )
        )

    total_received = sum(received.values(), ZERO)
    total_paid = sum(disbursed.values(), ZERO)
    return CashFlowHistory(
        entries=entries,
        as_of_date=as_of,
        period_start=first,
        total_cash_received=f"{money(total_received):.2f}",
        total_costs_paid=f"{money(total_paid):.2f}",
        net_cash_flow=f"{money(total_received - total_paid):.2f}",
        currency=currency,
    )
