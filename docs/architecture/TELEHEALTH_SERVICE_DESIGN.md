# Telehealth Service Architecture Design

**Service:** Telehealth Service  
**Port:** 8006  
**Framework:** FastAPI / SQLAlchemy 2.0  
**Domain Boundary:** Real-time audio/video consultations, session lifecycle orchestration, participant access tokens, and webhook event processing.

---

## 1. Domain Boundary & Core Philosophy

The Telehealth Service owns the real-time communications domain for virtual consultations within MediConnect. Its core responsibilities include:
1. **Virtual Room Provisioning:** Interfacing with meeting providers (Twilio Video, WebRTC, Zoom, Chime, Daily.co) via an abstracted provider interface to create, manage, and tear down secure communication rooms.
2. **Session Lifecycle State Machine:** Tracking virtual consultation states (`SCHEDULED`, `READY`, `ACTIVE`, `COMPLETED`, `CANCELLED`, `FAILED`) independently of clinical consultation records.
3. **Participant Token Distribution:** Issuing short-lived, cryptographically signed room access tokens strictly to authorized participants (doctor and patient linked to the session).
4. **Clinical Data Isolation:** **Zero PHI Storage.** The Telehealth Service strictly records operational metadata (join times, room statuses, packet events, disconnect codes). It never records, parses, or stores clinical diagnoses, doctor's notes, prescriptions, or medical histories.
5. **Event Auditing:** Recording granular session telemetry (`SESSION_CREATED`, `PARTICIPANT_JOINED`, `PARTICIPANT_LEFT`, `SESSION_STARTED`, `SESSION_ENDED`) for reliability and dispute resolution. Zero recording of audio, video, or clinical consultations.

---

## 2. Service Interactions & Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Patient
    actor Doctor
    participant Appt as Appointment Service (8003)
    participant Tele as Telehealth Service (8006)
    participant Prov as Meeting Provider (Mock/Twilio/WebRTC)
    participant Notif as Notification Service (8005)
    participant Clin as Clinical Service (8004)

    Note over Appt,Tele: Session Creation Trigger
    Doctor->>Tele: POST /api/v1/sessions (appointment_id)
    Tele->>Appt: GET /api/v1/internal/appointments/{id} (Verify validity)
    Appt-->>Tele: Appointment Verified (DOCTOR_ID, PATIENT_ID, STATUS=CONFIRMED)
    Tele->>Prov: create_meeting(room_name)
    Prov-->>Tele: MeetingRoom(room_id, join_url)
    Tele->>Tele: Persist TelehealthSession & SessionParticipants
    Tele->>Notif: POST /api/v1/notifications (Virtual room ready alert)

    Note over Doctor,Patient: Joining Virtual Consultation
    Doctor->>Tele: POST /api/v1/sessions/{id}/token (User=Doctor)
    Tele-->>Doctor: Short-Lived Access Token (1-hour expiration)
    Patient->>Tele: POST /api/v1/sessions/{id}/token (User=Patient)
    Tele-->>Patient: Short-Lived Access Token (1-hour expiration)
    
    Doctor->>Prov: Connect to Video Room using Token
    Patient->>Prov: Connect to Video Room using Token
    Prov->>Tele: Webhook (PARTICIPANT_JOINED)
    Tele->>Tele: Record SessionEvent
    
    Note over Doctor,Clin: Clinical Documentation in Clinical Service
    Doctor->>Clin: POST /api/v1/consultations (Independent record)
    
    Note over Doctor,Tele: Session Termination
    Doctor->>Tele: POST /api/v1/sessions/{id}/end
    Tele->>Prov: end_meeting(room_id)
    Tele->>Tele: Status = COMPLETED, ended_at=now()
    Tele->>Tele: Record Event SESSION_ENDED
```

---

## 3. Meeting Provider Abstraction

To decouple MediConnect from specific video vendors, the service defines an abstract base class `MeetingProvider`:

```python
class MeetingProvider(ABC):
    @abstractmethod
    async def create_meeting(self, room_name: str, scheduled_start: Optional[datetime] = None) -> MeetingRoom:
        ...

    @abstractmethod
    async def get_meeting(self, meeting_id: str) -> Optional[MeetingRoom]:
        ...

    @abstractmethod
    async def end_meeting(self, meeting_id: str) -> bool:
        ...

    @abstractmethod
    def generate_token(self, room_name: str, participant_identity: str, role: str) -> str:
        ...

    @abstractmethod
    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        ...
```

### Mock Provider Implementation
The production codebase defaults to `MockMeetingProvider`, which:
- Generates reproducible, cryptographically valid HMAC-SHA256 access tokens.
- Generates mock room URIs (`https://telehealth.mediconnect.local/rooms/{room_name}`).
- Validates webhook signatures using `X-Webhook-Signature` matching HMAC-SHA256 of the payload.
- Can be replaced by `TwilioVideoProvider` or `DailyVideoProvider` via dependency injection without modifying service or route code.

---

## 4. Lifecycle State Machine

1. **SCHEDULED:** Room metadata created; waiting for consultation window.
2. **READY:** Meeting room activated on provider; tokens may be requested.
3. **ACTIVE:** At least one participant has joined and session is marked in progress.
4. **COMPLETED:** Meeting concluded naturally by provider webhook or doctor completion action.
5. **CANCELLED:** Appointment was cancelled or doctor explicitly cancelled room before start.
6. **FAILED:** Provider failure or unrecoverable error during initialization.

---

## 5. Privacy & Clinical Separation Invariant

| Concern | Telehealth Service (8006) | Clinical Service (8004) |
|---|---|---|
| Medical Diagnosis | **Forbidden** (Never stored) | Primary Owner (`consultations.diagnosis`) |
| Prescription Orders | **Forbidden** (Never stored) | Primary Owner (`prescriptions`) |
| Video Room Status | **Primary Owner** (`telehealth_sessions`) | Read-only reference if linked |
| Participant Connectivity | **Primary Owner** (`session_events`) | Irrelevant to clinical documentation |
| Call Recordings | **Strictly Forbidden** (Zero audio/video recording retained or stored) | Irrelevant |

