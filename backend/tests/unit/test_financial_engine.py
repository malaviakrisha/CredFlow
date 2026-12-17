"""Unit tests for the pure Python Financial Calculation Engine (Strict Decimal, Zero-LLM Math)."""

from decimal import Decimal
import pytest
from app.services.financial_engine import FinancialEngine


def test_round_currency_half_up():
    """Verify ROUND_HALF_UP rounding behavior for monetary values."""
    # Standard half up
    assert FinancialEngine.round_currency(Decimal("10.005")) == Decimal("10.01")
    assert FinancialEngine.round_currency(Decimal("10.004")) == Decimal("10.00")
    assert FinancialEngine.round_currency(Decimal("10.0051")) == Decimal("10.01")
    assert FinancialEngine.round_currency(Decimal("0.000")) == Decimal("0.00")
    assert FinancialEngine.round_currency(Decimal("-5.005")) == Decimal("-5.01")


def test_profit_margin_zero_division_guard():
    """Rule 3 Guard: Profit margin must be None when contract_value <= 0 (Never divide by zero)."""
    # Contract value = 0 -> margin is None
    assert FinancialEngine.calculate_profit_margin(Decimal("0.00"), Decimal("1000.00")) is None

    # Negative contract value -> margin is None
    assert FinancialEngine.calculate_profit_margin(Decimal("-5000.00"), Decimal("500.00")) is None

    # Normal positive profit margin
    # (25000 / 100000) * 100 = 25.00%
    margin = FinancialEngine.calculate_profit_margin(Decimal("100000.00"), Decimal("25000.00"))
    assert margin == Decimal("25.00")

    # Negative profit margin (loss-making project)
    # (-15000 / 60000) * 100 = -25.00%
    neg_margin = FinancialEngine.calculate_profit_margin(Decimal("60000.00"), Decimal("-15000.00"))
    assert neg_margin == Decimal("-25.00")

    # High precision division (e.g. 1/3) rounds cleanly
    # (10000 / 30000) * 100 = 33.33%
    third_margin = FinancialEngine.calculate_profit_margin(Decimal("30000.00"), Decimal("10000.00"))
    assert third_margin == Decimal("33.33")


def test_net_cash_flow_calculation():
    """Net Cash Flow = Total Cash Received - Total Costs Paid (Cash Basis)."""
    # Positive cash flow
    ncf_pos = FinancialEngine.calculate_net_cash_flow(Decimal("75000.00"), Decimal("25000.00"))
    assert ncf_pos == Decimal("50000.00")

    # Negative cash flow (more paid out than received)
    ncf_neg = FinancialEngine.calculate_net_cash_flow(Decimal("10000.00"), Decimal("35000.00"))
    assert ncf_neg == Decimal("-25000.00")

    # Zero cash flow
    ncf_zero = FinancialEngine.calculate_net_cash_flow(Decimal("12345.67"), Decimal("12345.67"))
    assert ncf_zero == Decimal("0.00")


def test_outstanding_receivables_non_negative():
    """Outstanding receivables = Invoiced - Received, guarded to never be negative."""
    # Standard outstanding
    assert FinancialEngine.calculate_outstanding_receivables(
        Decimal("100000.00"), Decimal("45000.00")
    ) == Decimal("55000.00")

    # Fully paid -> 0.00
    assert FinancialEngine.calculate_outstanding_receivables(
        Decimal("50000.00"), Decimal("50000.00")
    ) == Decimal("0.00")

    # Overpaid or credited -> must clamp to 0.00
    assert FinancialEngine.calculate_outstanding_receivables(
        Decimal("20000.00"), Decimal("25000.00")
    ) == Decimal("0.00")


def test_estimated_profit_calculation():
    """Estimated Total Profit = Contract Value - (Costs Incurred + Estimated Remaining Costs)."""
    profit = FinancialEngine.calculate_estimated_profit(
        contract_value=Decimal("150000.00"),
        costs_incurred=Decimal("30000.00"),
        estimated_remaining_costs=Decimal("20000.00"),
    )
    # 150000 - (30000 + 20000) = 100000.00
    assert profit == Decimal("100000.00")


def test_proportional_expense_paid_calculation():
    """Verify proportional cash attribution for shared project expenses."""
    # ₹12,000 expense, ₹4,000 allocated to project (1/3 share), ₹6,000 total paid out
    # Project proportional paid share = (4000 / 12000) * 6000 = ₹2,000.00
    prop = FinancialEngine.calculate_expense_proportional_paid(
        allocated_amount=Decimal("4000.00"),
        total_expense_amount=Decimal("12000.00"),
        total_expense_paid=Decimal("6000.00"),
    )
    assert prop == Decimal("2000.00")

    # Zero total expense guard
    assert FinancialEngine.calculate_expense_proportional_paid(
        allocated_amount=Decimal("100.00"),
        total_expense_amount=Decimal("0.00"),
        total_expense_paid=Decimal("50.00"),
    ) == Decimal("0.00")

