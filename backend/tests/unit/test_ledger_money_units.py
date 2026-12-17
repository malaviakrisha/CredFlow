from decimal import Decimal as D
from uuid import UUID
from app.services.ledger import split_paid

def test_paid_allocation_conserves_minor_units():
    projects = [(UUID(int=i), D("1.00")) for i in range(1,4)]
    result = split_paid(D("1.00"), D("3.00"), projects)
    assert result == {UUID(int=1): D("0.34"), UUID(int=2): D("0.33"), UUID(int=3): D("0.33")}

def test_held_expense_cash_is_not_attributed_to_projects():
    projects = [(UUID(int=1),D("60.00")),(UUID(int=2),D("40.00"))]
    assert split_paid(D("60.00"),D("120.00"), projects) == {UUID(int=1):D("30.00"),UUID(int=2):D("20.00")}
