"""Tests for Refund operations and security checks."""

from decimal import Decimal
from fastapi.testclient import TestClient


def _create_paid_invoice_and_payment(client: TestClient, doctor_headers, patient_headers, amount=100.0):
    payload = {
        "patient_id": 25,
        "items": [
            {"description": "Office Visit", "quantity": 1.0, "unit_price": amount, "tax_amount": 0.0}
        ],
    }
    inv_res = client.post("/api/v1/invoices/", json=payload, headers=doctor_headers)
    inv_id = inv_res.json()["id"]

    pay_res = client.post(
        "/api/v1/payments/",
        json={"invoice_id": inv_id, "amount": amount},
        headers=patient_headers,
    )
    return inv_id, pay_res.json()["id"]


def test_only_admin_can_process_refunds(client: TestClient, doctor_headers, patient_headers, admin_headers):
    _, pay_id = _create_paid_invoice_and_payment(client, doctor_headers, patient_headers, amount=100.0)

    # Patient attempt -> 403
    p_res = client.post(
        "/api/v1/refunds/",
        json={"payment_id": pay_id, "amount": 50.0, "reason": "Patient requested"},
        headers=patient_headers,
    )
    assert p_res.status_code == 403

    # Doctor attempt -> 403
    d_res = client.post(
        "/api/v1/refunds/",
        json={"payment_id": pay_id, "amount": 50.0, "reason": "Doctor requested"},
        headers=doctor_headers,
    )
    assert d_res.status_code == 403

    # Admin attempt -> 201
    a_res = client.post(
        "/api/v1/refunds/",
        json={"payment_id": pay_id, "amount": 50.0, "reason": "Administrative adjustment"},
        headers=admin_headers,
    )
    assert a_res.status_code == 201
    assert a_res.json()["status"] == "succeeded"
    assert Decimal(a_res.json()["amount"]) == Decimal("50.00")


def test_refund_cannot_exceed_payment_amount(client: TestClient, doctor_headers, patient_headers, admin_headers):
    _, pay_id = _create_paid_invoice_and_payment(client, doctor_headers, patient_headers, amount=50.0)

    # Exceeding amount
    res = client.post(
        "/api/v1/refunds/",
        json={"payment_id": pay_id, "amount": 75.0, "reason": "Excessive refund"},
        headers=admin_headers,
    )
    assert res.status_code == 400
    assert "invalid refund amount" in res.json()["detail"].lower()

