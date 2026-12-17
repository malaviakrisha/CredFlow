"""Shared finance policies and read-only workspace reconciliation.

Incoming reversal means correction of an erroneous receipt, not a dated refund.
An expense cancellation never erases a disbursement from the cash ledger.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session
from app.models.expense import Expense, ExpenseAllocation, ExpensePayment, ExpenseStatus
from app.models.invoice import Invoice, InvoiceStatus
from app.models.payment import Payment, PaymentAllocation
from app.models.project import Project
from app.models.user import User

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_MONEY = Decimal("999999999999.99")
OPEN_INVOICE_STATUSES = (InvoiceStatus.ISSUED,)

def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)

def normalize_currency(value: str) -> str:
    return value.strip().upper()

def workspace_currency(db: Session, user_id: UUID) -> str:
    return normalize_currency(db.scalar(select(User.default_currency).where(User.id == user_id)) or "INR")

def require_workspace_currency(db: Session, user_id: UUID, requested: str | None) -> str:
    currency = workspace_currency(db, user_id)
    if requested and normalize_currency(requested) != currency:
        raise HTTPException(422, detail=f"This workspace records new transactions in {currency}. No currency conversion is applied.")
    return currency

def lock_workspace(db: Session, user_id: UUID) -> None:
    """Serialize financial mutations for the same small freelancer workspace."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()

def active_invoice_allocations(user_id: UUID, as_of: date | None = None):
    conditions = [Payment.user_id == user_id, Payment.is_reversed.is_(False),
                  Payment.currency == Invoice.currency, Invoice.user_id == user_id]
    if as_of is not None:
        conditions.append(Payment.payment_date <= as_of)
    return (select(PaymentAllocation.invoice_id.label("invoice_id"),
                   func.sum(PaymentAllocation.allocated_amount).label("amount"))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
            .where(*conditions).group_by(PaymentAllocation.invoice_id).subquery())

def split_paid(total_paid: Decimal, face: Decimal, allocations: list[tuple[UUID, Decimal]]) -> dict[UUID, Decimal]:
    """Apportion cents by largest remainder, with the unassigned share included."""
    if face <= ZERO or total_paid <= ZERO or not allocations:
        return {}
    allocated = sum((v for _, v in allocations), ZERO)
    denominator = max(face, allocated)
    paid = money(total_paid)
    shares = [(key, paid * amount / denominator) for key, amount in allocations]
    if denominator > allocated:
        shares.append((None, paid * (denominator - allocated) / denominator))
    rounded = {key: exact.quantize(CENT, rounding=ROUND_DOWN) for key, exact in shares}
    missing = int((paid - sum(rounded.values(), ZERO)) / CENT)
    order = sorted(shares, key=lambda pair: (-(pair[1] - rounded[pair[0]]), str(pair[0])))
    for key, _ in order[:missing]:
        rounded[key] += CENT
    return {key: amount for key, amount in rounded.items() if key is not None}

@dataclass
class LedgerTotals:
    total_invoiced: Decimal = ZERO
    allocated_receipts: Decimal = ZERO
    outstanding: Decimal = ZERO
    disputed: Decimal = ZERO
    costs_incurred: Decimal = ZERO
    costs_paid: Decimal = ZERO

@dataclass
class WorkspaceLedger:
    currency: str
    totals: LedgerTotals = field(default_factory=LedgerTotals)
    cash_received: Decimal = ZERO
    foreign_currency_records: int = 0
    clients: dict[UUID, LedgerTotals] = field(default_factory=dict)
    projects: dict[UUID, LedgerTotals] = field(default_factory=dict)

def workspace_ledger(db: Session, user_id: UUID, as_of: date | None = None, *, currency_override: str | None = None) -> WorkspaceLedger:
    """Group financial inputs once for dashboard, client and project read models."""
    currency = currency_override or workspace_currency(db, user_id)
    snap = WorkspaceLedger(currency)
    alloc = active_invoice_allocations(user_id, as_of)
    invoices = (select(Invoice.project_id, Invoice.client_id, Invoice.status, Invoice.total_amount,
                       Invoice.currency, func.coalesce(alloc.c.amount, ZERO))
                .outerjoin(alloc, alloc.c.invoice_id == Invoice.id).where(Invoice.user_id == user_id))
    if as_of is not None:
        invoices = invoices.where(Invoice.issue_date <= as_of)
    for project_id, client_id, status_value, bill, code, received in db.execute(invoices):
        if code != currency:
            snap.foreign_currency_records += 1
            continue
        scopes = (snap.totals, snap.projects.setdefault(project_id, LedgerTotals()),
                  snap.clients.setdefault(client_id, LedgerTotals()))
        due = max(ZERO, bill - received)
        if status_value in OPEN_INVOICE_STATUSES:
            for scope in scopes:
                scope.total_invoiced += bill
                scope.allocated_receipts += received
                scope.outstanding += due
        elif status_value == InvoiceStatus.DISPUTED:
            for scope in scopes:
                scope.disputed += due

    payment_query = select(Payment.currency, func.count(), func.sum(Payment.amount)).where(
        Payment.user_id == user_id, Payment.is_reversed.is_(False))
    if as_of is not None:
        payment_query = payment_query.where(Payment.payment_date <= as_of)
    for code, count, amount in db.execute(payment_query.group_by(Payment.currency)):
        if code == currency:
            snap.cash_received = amount
        else:
            snap.foreign_currency_records += count

    paid = select(ExpensePayment.expense_id, func.sum(ExpensePayment.amount).label("paid"))
    if as_of is not None:
        paid = paid.where(ExpensePayment.paid_date <= as_of)
    paid_by_expense = paid.group_by(ExpensePayment.expense_id).subquery()
    expenses = (select(Expense.id, Expense.status, Expense.total_amount, Expense.currency, Expense.incurred_date,
                      func.coalesce(paid_by_expense.c.paid, ZERO))
                .outerjoin(paid_by_expense, paid_by_expense.c.expense_id == Expense.id)
                .where(Expense.user_id == user_id))
    if as_of is not None:
        expenses = expenses.where((Expense.incurred_date <= as_of) | (paid_by_expense.c.paid > ZERO))
    allocations_by_expense: dict[UUID, list[tuple[UUID, Decimal]]] = {}
    links = (select(ExpenseAllocation.expense_id, ExpenseAllocation.project_id,
                    ExpenseAllocation.allocated_amount)
             .join(Expense, Expense.id == ExpenseAllocation.expense_id)
             .join(Project, Project.id == ExpenseAllocation.project_id)
             .where(Project.user_id == user_id, Expense.user_id == user_id,
                    Project.currency == currency, Expense.currency == currency))
    for expense_id, project_id, amount in db.execute(links):
        allocations_by_expense.setdefault(expense_id, []).append((project_id, amount))
    for expense_id, status_value, face, code, incurred_date, spent in db.execute(expenses):
        if code != currency:
            snap.foreign_currency_records += 1
            continue
        snap.totals.costs_paid += spent
        links = allocations_by_expense.get(expense_id, [])
        if status_value != ExpenseStatus.CANCELLED and (as_of is None or incurred_date <= as_of):
            snap.totals.costs_incurred += face
            for project_id, amount in links:
                snap.projects.setdefault(project_id, LedgerTotals()).costs_incurred += amount
        for project_id, amount in split_paid(spent, face, links).items():
            snap.projects.setdefault(project_id, LedgerTotals()).costs_paid += amount
    return snap
