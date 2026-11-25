"""Tests for Invoice management and role permissions."""

from decimal import Decimal
from fastapi.testclient import TestClient


def test_patient_cannot_create_invoice(client: TestClient, patient_headers):
    payload = {
        "patient_id": 25,
        "items": [
            {"description": "Consultation Fee", "quantity": 1.0, "unit_price": 100.0, "tax_amount": 0.0}
        ],
    }
    response = client.post("/api/v1/invoices/", json=payload, headers=patient_headers)
    assert response.status_code == 403


def test_doctor_creates_invoice_with_accurate_decimal_math(client: TestClient, doctor_headers, patient_headers, other_patient_headers):
    payload = {
        "patient_id": 25,
        "currency": "USD",
        "items": [
            {"description": "General Checkup", "quantity": 2.0, "unit_price": 50.0, "tax_amount": 5.0},
            {"description": "Lab Panel", "quantity": 1.0, "unit_price": 45.0, "tax_amount": 0.0},
        ],
    }
    response = client.post("/api/v1/invoices/", json=payload, headers=doctor_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["invoice_number"].startswith("INV-")
    assert Decimal(data["subtotal"]) == Decimal("145.00")
    assert Decimal(data["tax_amount"]) == Decimal("5.00")
    assert Decimal(data["total_amount"]) == Decimal("150.00")
    assert data["status"] == "issued"
    invoice_id = data["id"]

    # Patient 25 can view their invoice
    p_res = client.get(f"/api/v1/invoices/{invoice_id}", headers=patient_headers)
    assert p_res.status_code == 200
    assert p_res.json()["id"] == invoice_id

    # Other patient 99 is forbidden
    other_res = client.get(f"/api/v1/invoices/{invoice_id}", headers=other_patient_headers)
    assert other_res.status_code == 403

    # Doctor can view
    d_res = client.get(f"/api/v1/invoices/{invoice_id}", headers=doctor_headers)
    assert d_res.status_code == 200

