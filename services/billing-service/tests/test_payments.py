"""Tests for Payment processing and state transitions."""

from decimal import Decimal
from fastapi.testclient import TestClient


def _create_test_invoice(client: TestClient, doctor_headers, patient_id=25, total=150.0) -> int:
    payload = {
        "patient_id": patient_id,
        "items": [
            {"description": "Service Charge", "quantity": 1.0, "unit_price": total, "tax_amount": 0.0}
        ],
    }
    res = client.post("/api/v1/invoices/", json=payload, headers=doctor_headers)
    return res.json()["id"]


def test_partial_and_full_payment_transitions(client: TestClient, doctor_headers, patient_headers):
    inv_id = _create_test_invoice(client, doctor_headers, patient_id=25, total=150.0)

    # 1. Partial payment: $50
    pay_res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert pay_res1.status_code == 201
    assert pay_res1.json()["status"] == "succeeded"

    # Verify invoice status is 'partially_paid'
    inv_res = client.get(f"/api/v1/invoices/{inv_id}", headers=patient_headers)
    assert inv_res.json()["status"] == "partially_paid"

    # 2. Final payment: $100
    pay_res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 100.0, "payment_method": "credit_card"},
        headers=patient_headers,
    )
    assert pay_res2.status_code == 201

    # Verify invoice status is 'paid' and paid_at is set
    inv_res2 = client.get(f"/api/v1/invoices/{inv_id}", headers=patient_headers)
    assert inv_res2.json()["status"] == "paid"
    assert inv_res2.json()["paid_at"] is not None


def test_payment_idempotency(client: TestClient, doctor_headers, patient_headers):
    inv_id = _create_test_invoice(client, doctor_headers, patient_id=25, total=50.0)
    key = "idem-key-abc-123"

    res1 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res1.status_code == 201
    pay_id1 = res1.json()["id"]

    # Replay
    res2 = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "idempotency_key": key},
        headers=patient_headers,
    )
    assert res2.status_code == 201
    assert res2.json()["id"] == pay_id1


def test_declined_payment_handling(client: TestClient, doctor_headers, patient_headers):
    inv_id = _create_test_invoice(client, doctor_headers, patient_id=25, total=50.0)
    res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": 50.0, "payment_token": "tok_fail"},
        headers=patient_headers,
    )
    assert res.status_code == 400
    assert "declined" in res.json()["detail"].lower()

