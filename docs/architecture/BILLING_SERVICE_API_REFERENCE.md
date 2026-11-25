# Billing Service API Reference

**Base URL:** `http://localhost:8007`  
**API Prefix:** `/api/v1`  
**Authentication:** Bearer JWT in `Authorization` header, or `X-Internal-Service-Key` for service-to-service calls.

---

## 1. Health Endpoints

### 1.1 `GET /health`
Liveness probe.
- **Auth Required:** None
- **Response 200:**
```json
{
  "status": "ok",
  "service": "billing-service",
  "version": "1.0.0"
}
```

### 1.2 `GET /health/ready`
Readiness probe checking database connectivity.
- **Auth Required:** None
- **Response 200:**
```json
{
  "status": "ready",
  "service": "billing-service",
  "database": "connected"
}
```

---

## 2. Invoices

### 2.1 `POST /api/v1/invoices/`
Create a new invoice with itemized entries.
- **Auth Required:** Bearer Token (Doctor, Staff, or Admin)
- **Request Body:**
```json
{
  "patient_id": 25,
  "appointment_id": 105,
  "currency": "USD",
  "due_at": "2026-12-01T00:00:00Z",
  "items": [
    {
      "description": "Virtual Consultation (30 min)",
      "quantity": 1.0,
      "unit_price": 100.00,
      "tax_amount": 5.00
    },
    {
      "description": "Prescription Processing Fee",
      "quantity": 1.0,
      "unit_price": 15.00,
      "tax_amount": 0.00
    }
  ]
}
```
- **Response 201 Created:**
```json
{
  "id": 1,
  "invoice_uuid": "3a70be6b-8b01-447a-8288-7517c37b7b1b",
  "invoice_number": "INV-2026-000001",
  "patient_id": 25,
  "appointment_id": 105,
  "subtotal": "115.00",
  "tax_amount": "5.00",
  "discount_amount": "0.00",
  "total_amount": "120.00",
  "currency": "USD",
  "status": "issued",
  "issued_at": "2026-11-23T21:20:00Z",
  "due_at": "2026-12-01T00:00:00Z",
  "paid_at": null,
  "created_at": "2026-11-23T21:20:00Z",
  "updated_at": "2026-11-23T21:20:00Z",
  "items": [
    {
      "id": 1,
      "invoice_id": 1,
      "description": "Virtual Consultation (30 min)",
      "quantity": "1.00",
      "unit_price": "100.00",
      "tax_amount": "5.00",
      "line_total": "105.00",
      "created_at": "2026-11-23T21:20:00Z"
    },
    {
      "id": 2,
      "invoice_id": 1,
      "description": "Prescription Processing Fee",
      "quantity": "1.00",
      "unit_price": "15.00",
      "tax_amount": "0.00",
      "line_total": "15.00",
      "created_at": "2026-11-23T21:20:00Z"
    }
  ]
}
```

### 2.2 `GET /api/v1/invoices/`
List invoices. Patients see only their own invoices. Doctors and Admins can query all or filter by `patient_id`.
- **Auth Required:** Bearer Token
- **Parameters:** `patient_id` (optional int), `skip` (int), `limit` (int)
- **Response 200:** Array of Invoice objects.

### 2.3 `GET /api/v1/invoices/{invoice_id}`
Retrieve a single invoice.
- **Auth Required:** Bearer Token (Patient must own the invoice, or Doctor/Admin)
- **Response 200:** Invoice detail object.
- **Response 403:** Forbidden if another patient's invoice.

---

## 3. Payments

### 3.1 `POST /api/v1/payments/`
Process a payment charge against an issued invoice.
- **Auth Required:** Bearer Token (Patient owning invoice, or Staff/Admin)
- **Request Body:**
```json
{
  "invoice_id": 1,
  "amount": 120.00,
  "payment_method": "credit_card",
  "idempotency_key": "pay-appt105-attempt1",
  "payment_token": "tok_mock_success"
}
```
- **Response 201 Created:**
```json
{
  "id": 1,
  "payment_uuid": "e81d4f20-b44c-4734-b258-0ad562d512a2",
  "invoice_id": 1,
  "patient_id": 25,
  "provider": "mock",
  "provider_transaction_id": "txn_mock_8c7f21a4",
  "amount": "120.00",
  "currency": "USD",
  "status": "succeeded",
  "payment_method": "credit_card",
  "idempotency_key": "pay-appt105-attempt1",
  "initiated_at": "2026-11-23T21:22:00Z",
  "completed_at": "2026-11-23T21:22:01Z",
  "created_at": "2026-11-23T21:22:00Z"
}
```

### 3.2 `GET /api/v1/payments/invoice/{invoice_id}`
Retrieve payment history for an invoice.
- **Auth Required:** Bearer Token (Patient or Staff/Admin)
- **Response 200:** Array of Payment records.

---

## 4. Refunds

### 4.1 `POST /api/v1/refunds/`
Process a refund against a succeeded payment.
- **Auth Required:** Bearer Token (Admin Role Only)
- **Request Body:**
```json
{
  "payment_id": 1,
  "amount": 50.00,
  "reason": "Billing adjustment for cancelled lab item"
}
```
- **Response 201 Created:**
```json
{
  "id": 1,
  "refund_uuid": "4c942eb1-766b-4eef-b12e-13c5bc4a413d",
  "payment_id": 1,
  "amount": "50.00",
  "reason": "Billing adjustment for cancelled lab item",
  "status": "succeeded",
  "provider_refund_id": "ref_mock_6e4c7b2a",
  "requested_by_id": 1,
  "processed_at": "2026-11-23T21:25:00Z",
  "created_at": "2026-11-23T21:25:00Z"
}
```

---

## 5. Webhooks & Ledgers

### 5.1 `GET /api/v1/transactions/invoice/{invoice_id}`
Retrieve immutable financial ledger movements for an invoice.
- **Auth Required:** Bearer Token
- **Response 200:** Array of Transaction records (`charge`, `refund`, `adjustment`).

### 5.2 `POST /api/v1/webhooks/payment`
Receive gateway notifications (Stripe / Mock).
- **Auth Required:** `X-Webhook-Signature` matching HMAC-SHA256 signature.
- **Response 200:** `{"received": true}`.

