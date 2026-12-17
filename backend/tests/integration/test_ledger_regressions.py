"""Cross-view money checks using the disposable PostgreSQL test runner."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def signed_in(currency="INR"):
    c = TestClient(app)
    registration = c.post("/api/v1/auth/register", json={
        "email": f"fixture-{uuid4().hex}@example.com", "password": "Fixture-password-2026!",
        "full_name": "Synthetic CredFlow fixture", "default_currency": currency,
    })
    assert registration.status_code == 201, registration.text
    return c


def seeded(c):
    a = c.post("/api/v1/clients", json={"name": "Synthetic client"})
    assert a.status_code == 201, a.text
    client = a.json()["id"]
    p = c.post("/api/v1/projects", json={"client_id":client,"name":"Fixture project","contract_value":"1000.00"})
    assert p.status_code == 201, p.text
    project = p.json()["id"]
    i = c.post("/api/v1/invoices", json={"project_id":project,"invoice_number":"SYNTH-001",
        "issue_date":date.today().isoformat(),"due_date":date.today().isoformat(),
        "items":[{"description":"fixture line","quantity":"1","unit_price":"1000.00"}]})
    assert i.status_code == 201, i.text
    return client, project, i.json()["id"]


def test_expense_and_receipt_reconcile_across_views():
    c = signed_in()
    client, project, invoice = seeded(c)
    today = date.today().isoformat()
    received = c.post("/api/v1/payments", json={"client_id":client,"amount":"400.00","payment_date":today,
        "idempotency_key":"fixture-receipt","allocations":[{"invoice_id":invoice,"allocated_amount":"300.00"}]})
    assert received.status_code == 201, received.text
    assert received.json()["unallocated_amount"] == "100.00"
    exp = c.post("/api/v1/expenses", json={"vendor_name":"Synthetic vendor","incurred_date":today,
        "total_amount":"200.00","allocations":[{"project_id":project,"allocated_amount":"200.00"}]})
    assert exp.status_code == 201, exp.text
    expid = exp.json()["id"]
    payment_url = f"/api/v1/expenses/{expid}/payments"
    payload = {"amount":"80.00","paid_date":today,"idempotency_key":"vendor-disbursement"}
    paid = c.post(payment_url, json=payload)
    assert paid.status_code == 201, paid.text
    assert c.post(payment_url, json=payload).json()["id"] == paid.json()["id"]
    assert c.post(payment_url, json={**payload,"amount":"81.00"}).status_code == 409
    assert c.post(payment_url, json={"amount":"121.00","paid_date":today}).status_code == 422
    assert c.delete(f"/api/v1/expenses/{expid}").status_code == 409
    assert c.patch(f"/api/v1/invoices/{invoice}",json={"status":"cancelled"}).status_code == 409

    exp_list = c.get("/api/v1/expenses").json()
    assert exp_list[0]["paid_total"] == "80.00"
    assert exp_list[0]["amount_remaining"] == "120.00"
    for key, amount in {
        "total_cash_received":"400.00", "total_costs_paid":"80.00",
        "net_cash_flow":"320.00", "outstanding_receivables":"700.00",
    }.items():
        assert c.get("/api/v1/analytics/overview").json()[key] == amount
    assert c.get("/api/v1/invoices",params={"derived_status":"partially_paid"}).json()[0]["amount_due"] == "700.00"
    assert c.get("/api/v1/clients").json()[0]["outstanding_balance"] == "700.00"
    assert c.get(f"/api/v1/projects/{project}").json()["outstanding_invoices"] == "700.00"
    history = c.get("/api/v1/analytics/cash-flow",params={"months":6}).json()
    assert len(history["entries"]) == 6
    assert Decimal(history["entries"][-1]["net_flow"]) == Decimal("320.00")
    assert c.post(f"/api/v1/payments/{received.json()['id']}/reverse").status_code == 200
    assert c.get("/api/v1/analytics/overview").json()["outstanding_receivables"] == "1000.00"
    assert c.get("/api/v1/clients").json()[0]["outstanding_balance"] == "1000.00"
    assert c.get(f"/api/v1/projects/{project}").json()["outstanding_invoices"] == "1000.00"
    assert c.get(f"/api/v1/invoices/{invoice}").json()["amount_due"] == "1000.00"


def test_simultaneous_allocations_cannot_exceed_invoice_balance():
    c = signed_in()
    client, _, invoice = seeded(c)
    cookie = dict(c.cookies)
    def allocate(unique):
        with TestClient(app, cookies=cookie) as separate:
            return separate.post("/api/v1/payments", json={"client_id":client,"amount":"600.00",
                "payment_date":date.today().isoformat(), "idempotency_key":unique,
                "allocations":[{"invoice_id":invoice,"allocated_amount":"600.00"}]}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(allocate, ["one","two"])) == [201,422]
    assert c.get(f"/api/v1/invoices/{invoice}").json()["amount_due"] == "400.00"


def test_foreign_currency_and_fractional_minor_unit_are_not_posted():
    c = signed_in()
    client, _, invoice = seeded(c)
    base = {"client_id":client,"payment_date":date.today().isoformat(),
            "allocations":[{"invoice_id":invoice,"allocated_amount":"10.00"}]}
    assert c.post("/api/v1/payments",json={**base,"amount":"10.00","currency":"USD"}).status_code == 422
    assert c.post("/api/v1/payments",json={**base,"amount":"10.001"}).status_code == 422
    assert c.get("/api/v1/analytics/overview").json()["total_cash_received"] == "0.00"
