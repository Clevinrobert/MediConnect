# Notification Service Cross-Service Integration Guide

**Service:** Notification Service  
**Port:** 8005  

---

## 1. Upstream Microservice Integration Patterns

The Notification Service acts as a central event consumer for domain lifecycle events emitted across MediConnect microservices:

```
+-----------------------------------------------------------------------------------+
|                             MediConnect Ecosystem                                 |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  +--------------------+                                                           |
|  | Appointment Svc    | -- APPOINTMENT_BOOKED -----------------\                  |
|  | (Port 8003)        | -- APPOINTMENT_CANCELLED --------------\                  |
|  +--------------------+ -- APPOINTMENT_RESCHEDULED ------------\                  |
|                                                                 \                 |
|  +--------------------+                                          v                |
|  | Clinical Service   | -- PRESCRIPTION_ISSUED ------------->  [Notification Svc] |
|  | (Port 8004)        | -- CONSULTATION_COMPLETED ---------->  [  Port 8005     ] |
|  +--------------------+                                         ^                 |
|                                                                /                  |
|  +--------------------+                                       /                   |
|  | Django Monolith /  | -- USER_PASSWORD_RESET --------------/                    |
|  | Identity Service   | -- WELCOME_ONBOARDING ----------------                    |
|  +--------------------+                                                           |
+-----------------------------------------------------------------------------------+
```

---

## 2. Machine-to-Machine Integration Specification

All inter-service HTTP calls authenticate using the `X-Internal-Service-Key` header with constant-time HMAC validation.

### Example: Emitting Event from Appointment Service (Python httpx)

```python
import httpx

async def notify_appointment_booked(appointment, patient):
    payload = {
        "event_type": "APPOINTMENT_BOOKED",
        "user_id": patient.user_id,
        "resource_type": "appointment",
        "resource_id": str(appointment.id),
        "deduplication_key": f"appt-{appointment.id}-booked",
        "channels": ["in_app", "email", "sms"],
        "recipient_email": patient.email,
        "recipient_phone": patient.phone_number,
        "payload": {
            "patient_name": f"{patient.first_name} {patient.last_name}",
            "appointment_date": str(appointment.appointment_date),
            "appointment_time": str(appointment.start_time),
        }
    }
    headers = {"X-Internal-Service-Key": settings.INTERNAL_SERVICE_KEY}
    async with httpx.AsyncClient(timeout=5.0) as client:
        await client.post("http://localhost:8005/api/v1/internal/events", json=payload, headers=headers)
```

---

## 3. Clinical Privacy Invariant in Cross-Service Events

To ensure HIPAA / GDPR compliance:
- Clinical Service emits `PRESCRIPTION_ISSUED` containing only `prescription_id` and generic portal link.
- **Never include**:
  - Diagnostic ICD-10 or clinical codes
  - Medication names (e.g. "Amoxicillin", "Sertraline")
  - Medication dosages or frequency
  - Doctor's internal consultation notes
- The Notification Service template engine enforces this invariant by stripping all forbidden clinical keys if mistakenly passed in context.

