"""Unit tests for ForecastService and rule-based heuristics."""

from datetime import date
from decimal import Decimal
import pytest

from app.services.forecast_service import ForecastService


def test_calculate_3_month_moving_average_exact():
    """Verify 3-month moving average produces exact Decimal calculations."""
    # Month 1: 30000, Month 2: 45000, Month 3: 45000 -> Sum = 120000 -> Mean = 40000.00
    receipts = [Decimal("30000.00"), Decimal("45000.00"), Decimal("45000.00")]
    pred, low, high = ForecastService.calculate_3_month_moving_average(receipts)

    assert pred == Decimal("40000.00")
    # Variance = ((30000-40000)^2 + (45000-40000)^2 + (45000-40000)^2) / 3
    # Variance = (100,000,000 + 25,000,000 + 25,000,000) / 3 = 150,000,000 / 3 = 50,000,000
    # sqrt(50,000,000) approx 7071.07
    assert low == Decimal("32928.93")
    assert high == Decimal("47071.07")
    assert low <= pred <= high


def test_calculate_3_month_moving_average_zero_floor():
    """Ensure lower confidence interval never dips below 0.00."""
    receipts = [Decimal("100.00"), Decimal("0.00"), Decimal("5000.00")]
    pred, low, high = ForecastService.calculate_3_month_moving_average(receipts)

    assert pred > Decimal("0.00")
    assert low >= Decimal("0.00")
    assert high >= pred


def test_calculate_3_month_moving_average_requires_3_values():
    """Verify ValueError is raised if input does not contain exactly 3 values."""
    with pytest.raises(ValueError, match="Expected exactly 3 monthly values"):
        ForecastService.calculate_3_month_moving_average([Decimal("100.00"), Decimal("200.00")])

    with pytest.raises(ValueError, match="Expected exactly 3 monthly values"):
        ForecastService.calculate_3_month_moving_average([
            Decimal("1.00"),
            Decimal("2.00"),
            Decimal("3.00"),
            Decimal("4.00"),
        ])


def test_get_next_month_period():
    """Verify calendar roll-over logic for next month target string."""
    assert ForecastService.get_next_month_period(date(2026, 1, 15)) == "2026-02"
    assert ForecastService.get_next_month_period(date(2026, 11, 30)) == "2026-12"
    assert ForecastService.get_next_month_period(date(2026, 12, 1)) == "2027-01"

