# MediConnect — Billing Service (Port 8007)

Part of the MediConnect Microservices Architecture. Handles invoice generation, payment processing, refund handling, transaction logging, and payment provider integrations.

## Features
- Strict Decimal financial calculations (no floating-point rounding issues)
- Provider abstraction (`BasePaymentProvider`, `MockPaymentProvider`)
- Integration with Appointment Service (8003) & Notification Service (8005)
- Automated single-entry transaction audit history (`transactions` table)
- Webhook signature verification and card masking security

