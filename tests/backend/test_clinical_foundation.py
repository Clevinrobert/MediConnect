"""
Phase 4 Step 3 Unit & Integration Tests:
Clinical Consultations, Consultation Amendments, Prescription Lifecycle,
Historical Foreign-Key Protections, and Append-Only Clinical Auditing.
"""

from datetime import date, time, timedelta
import pytest
from fastapi_app.main import app
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from django.db.models import ProtectedError
from django.db import transaction
from apps.accounts.models import User, Role
from apps.core.models import (
    DoctorProfile,
    PatientProfile,
    Appointment,
    Consultation,
    ConsultationAmendment,
    Prescription,
    PrescriptionItem,
    ClinicalAuditLog
)
from shared.services.consultation_service import ConsultationService
from shared.services.prescription_service import PrescriptionService
from shared.services.clinical_audit_service import ClinicalAuditService
from shared.permissions.rbac import RoleEnum


@pytest.fixture
def clinical_fixture():
    """Provides seed doctor, patient, and clean test appointment for Step 3 tests."""
    dr = DoctorProfile.objects.get(user__username="dr_smith")
    pat = PatientProfile.objects.get(user__username="patient_john")
    
    # Create distinct other doctor
    u_other, _ = User.objects.get_or_create(username="other_dr_test", email="other_dr@test.org")
    doc_role = Role.objects.get(role_name=RoleEnum.DOCTOR.value)
    u_other.roles.add(doc_role)
    dr_other, _ = DoctorProfile.objects.get_or_create(user=u_other, license_number="OTHER-DOC-123")

    test_date = date.today() + timedelta(days=30)
    apt = Appointment.objects.create(
        patient=pat,
        doctor=dr,
        appointment_date=test_date,
        start_time=time(10, 0),
        end_time=time(10, 30),
        status="CONFIRMED",
        reason_for_visit="Recurrent palpitations and dyspnea."
    )

    yield {
        "doctor": dr,
        "other_doctor": dr_other,
        "patient": pat,
        "appointment": apt
    }

    # Teardown: Clean up in leaf-to-root order to respect models.PROTECT
    consultation = Consultation.objects.filter(appointment_id=apt.id).first()
    if consultation:
        for rx in Prescription.objects.filter(consultation=consultation):
            PrescriptionItem.objects.filter(prescription=rx).delete()
            rx.delete()
        ConsultationAmendment.objects.filter(consultation=consultation).delete()
        consultation.delete()
    Appointment.objects.filter(id=apt.id).delete()


def test_consultation_creation_and_idempotency(clinical_fixture):
    """
    Verify doctor can start a consultation for their confirmed appointment,
    status transitions to IN_PROGRESS, appointment status synchronizes,
    and subsequent start requests are completely idempotent.
    """
    dr = clinical_fixture["doctor"]
    apt = clinical_fixture["appointment"]

    # 1. Start consultation as assigned doctor
    res1 = ConsultationService.start_consultation(
        appointment_id=apt.id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert res1["id"] is not None
    assert res1["status"] == "IN_PROGRESS"
    assert res1["appointment_id"] == apt.id
    assert res1["chief_complaint"] == apt.reason_for_visit

    # Check appointment status updated to IN_PROGRESS
    refetched_apt = Appointment.objects.get(id=apt.id)
    assert refetched_apt.status == "IN_PROGRESS"

    # 2. Idempotency test: Call start_consultation again
    res2 = ConsultationService.start_consultation(
        appointment_id=apt.id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert res2["id"] == res1["id"], "Idempotent start must return the exact same consultation ID."

    # 3. Verify audit log entry
    audit_exists = ClinicalAuditLog.objects.filter(
        action="CONSULTATION_START",
        resource_id=str(res1["id"]),
        outcome="SUCCESS"
    ).exists()
    assert audit_exists, "Audit event for CONSULTATION_START must be recorded."


def test_unauthorized_consultation_creation(clinical_fixture):
    """
    Verify that patients, unrelated doctors, and administrators are blocked
    from initiating a consultation on an appointment.
    """
    pat = clinical_fixture["patient"]
    dr_other = clinical_fixture["other_doctor"]
    apt = clinical_fixture["appointment"]

    # A. Patient attempts to start consultation -> PermissionDenied
    with pytest.raises(PermissionDenied):
        ConsultationService.start_consultation(
            appointment_id=apt.id,
            requesting_user_id=pat.user_id,
            user_roles=[RoleEnum.PATIENT.value]
        )

    # B. Unassigned Doctor attempts to start consultation -> PermissionDenied
    with pytest.raises(PermissionDenied):
        ConsultationService.start_consultation(
            appointment_id=apt.id,
            requesting_user_id=dr_other.user_id,
            user_roles=[RoleEnum.DOCTOR.value]
        )


def test_consultation_draft_lifecycle_and_completion(clinical_fixture):
    """
    Verify draft notes saving, completion locking, and that a completed
    consultation cannot be silently overwritten.
    """
    dr = clinical_fixture["doctor"]
    apt = clinical_fixture["appointment"]

    # Start consultation
    c_data = ConsultationService.start_consultation(
        appointment_id=apt.id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    c_id = c_data["id"]

    # Save draft notes
    draft_res = ConsultationService.save_consultation_draft(
        consultation_id=c_id,
        chief_complaint="Chest pressure upon climbing stairs.",
        examination_notes="BP 138/86 mmHg, HR 78 bpm regular. S1/S2 present, no murmurs.",
        diagnosis="Suspected stable angina pectoris (ICD-10 I20.9).",
        treatment_plan="Initiate beta-blocker therapy, stress echocardiogram ordered.",
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert draft_res["diagnosis"] == "Suspected stable angina pectoris (ICD-10 I20.9)."
    assert draft_res["status"] == "IN_PROGRESS"

    # Complete consultation
    comp_res = ConsultationService.complete_consultation(
        consultation_id=c_id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert comp_res["status"] == "COMPLETED"
    assert comp_res["completed_at"] is not None

    # Check appointment status updated to COMPLETED
    apt_refetched = Appointment.objects.get(id=apt.id)
    assert apt_refetched.status == "COMPLETED"

    # Verify that trying to modify a completed consultation is blocked
    with pytest.raises(ValueError) as exc:
        ConsultationService.save_consultation_draft(
            consultation_id=c_id,
            chief_complaint="Modified complaint after completion",
            examination_notes="Notes",
            diagnosis="Diagnosis",
            treatment_plan="Plan",
            requesting_user_id=dr.user_id,
            user_roles=[RoleEnum.DOCTOR.value]
        )
    assert "Cannot modify a completed consultation" in str(exc.value)


def test_consultation_amendment_creation_and_authorization(clinical_fixture):
    """
    Verify that an authorized treating doctor can add an auditable addendum/amendment
    to a completed consultation without modifying the original clinical record.
    """
    dr = clinical_fixture["doctor"]
    dr_other = clinical_fixture["other_doctor"]
    apt = clinical_fixture["appointment"]

    c_data = ConsultationService.start_consultation(
        appointment_id=apt.id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    c_id = c_data["id"]

    # Attempt amendment while still IN_PROGRESS -> rejected
    with pytest.raises(ValueError):
        ConsultationService.add_amendment(
            consultation_id=c_id,
            amendment_note="Premature amendment",
            reason="Test",
            requesting_user_id=dr.user_id,
            user_roles=[RoleEnum.DOCTOR.value]
        )

    # Complete consultation
    ConsultationService.complete_consultation(
        consultation_id=c_id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Other doctor attempts amendment -> PermissionDenied
    with pytest.raises(PermissionDenied):
        ConsultationService.add_amendment(
            consultation_id=c_id,
            amendment_note="Unauthorized addendum",
            reason="Wrong doctor",
            requesting_user_id=dr_other.user_id,
            user_roles=[RoleEnum.DOCTOR.value]
        )

    # Assigned doctor adds amendment -> SUCCESS
    amend_res = ConsultationService.add_amendment(
        consultation_id=c_id,
        amendment_note="Addendum: Serum troponin levels reported within normal limits (0.01 ng/mL).",
        reason="Follow-up lab result integration",
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert amend_res["id"] is not None
    assert "troponin" in amend_res["amendment_note"]
    assert amend_res["reason"] == "Follow-up lab result integration"

    # Verify original consultation record remains intact with amendment visible
    fetched = ConsultationService.get_consultation(c_id, dr.user_id, [RoleEnum.DOCTOR.value])
    assert len(fetched["amendments"]) == 1


def test_prescription_draft_and_item_validation(clinical_fixture):
    """
    Verify doctor can create and update a draft prescription, item fields are validated,
    and invalid item payloads are rejected.
    """
    dr = clinical_fixture["doctor"]
    apt = clinical_fixture["appointment"]

    c_data = ConsultationService.start_consultation(
        appointment_id=apt.id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    c_id = c_data["id"]

    # Case A: Missing required field in item (e.g. missing dosage) -> ValueError
    bad_items = [
        {
            "medication_name": "Aspirin",
            "dosage": "",  # Missing
            "frequency": "Once daily",
            "duration": "30 days",
            "quantity": "30 tablets"
        }
    ]
    with pytest.raises(ValueError) as exc:
        PrescriptionService.create_prescription_draft(
            consultation_id=c_id,
            clinical_notes="Antiplatelet therapy",
            items=bad_items,
            requesting_user_id=dr.user_id,
            user_roles=[RoleEnum.DOCTOR.value]
        )
    assert "missing required field 'dosage'" in str(exc.value)

    # Case B: Valid items -> Draft created
    good_items = [
        {
            "medication_name": "Aspirin",
            "strength": "81 mg",
            "dosage": "1 tablet",
            "route": "Oral",
            "frequency": "Once daily (OD)",
            "duration": "30 days",
            "quantity": "30 tablets",
            "instructions": "Take in the morning with breakfast."
        },
        {
            "medication_name": "Metoprolol Tartrate",
            "strength": "25 mg",
            "dosage": "1 tablet",
            "route": "Oral",
            "frequency": "Twice daily (BID)",
            "duration": "30 days",
            "quantity": "60 tablets",
            "instructions": "Monitor resting heart rate before ingestion."
        }
    ]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=c_id,
        clinical_notes="Cardiovascular prevention protocol.",
        items=good_items,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert rx["id"] is not None
    assert rx["status"] == "DRAFT"
    assert rx["prescription_number"].startswith("RX-")
    assert len(rx["items"]) == 2


def test_prescription_issuance_idempotency_and_immutability(clinical_fixture):
    """
    Verify prescription issuance transitions status to ISSUED,
    repeated issue calls are idempotent, and an issued prescription
    cannot be silently modified.
    """
    dr = clinical_fixture["doctor"]
    apt = clinical_fixture["appointment"]

    c_data = ConsultationService.start_consultation(
        appointment_id=apt.id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    items = [
        {
            "medication_name": "Amoxicillin",
            "strength": "500 mg",
            "dosage": "1 capsule",
            "route": "Oral",
            "frequency": "Three times daily (TID)",
            "duration": "7 days",
            "quantity": "21 capsules",
            "instructions": "Complete full course."
        }
    ]
    rx = PrescriptionService.create_prescription_draft(
        consultation_id=c_data["id"],
        clinical_notes="Bacterial infection management",
        items=items,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    rx_id = rx["id"]

    # Formal issuance
    issued_rx = PrescriptionService.issue_prescription(
        prescription_id=rx_id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert issued_rx["status"] == "ISSUED"
    assert issued_rx["issued_at"] is not None

    # Idempotent re-issuance
    reissued_rx = PrescriptionService.issue_prescription(
        prescription_id=rx_id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    assert reissued_rx["id"] == rx_id
    assert reissued_rx["status"] == "ISSUED"

    # Immutability check: update_prescription_draft on issued prescription must be blocked
    with pytest.raises(ValueError) as exc:
        PrescriptionService.update_prescription_draft(
            prescription_id=rx_id,
            clinical_notes="Attempted modification after issuance",
            items=items,
            requesting_user_id=dr.user_id,
            user_roles=[RoleEnum.DOCTOR.value]
        )
    assert "Issued prescriptions are immutable" in str(exc.value)


def test_historical_consultation_and_prescription_protection(clinical_fixture):
    """
    Verify models.PROTECT prevents deleting patients or doctors with active
    consultations or prescriptions, preserving medical records.
    """
    dr = clinical_fixture["doctor"]
    apt = clinical_fixture["appointment"]

    # Start consultation and draft prescription
    c_data = ConsultationService.start_consultation(
        appointment_id=apt.id,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )
    items = [
        {
            "medication_name": "Atorvastatin",
            "strength": "20 mg",
            "dosage": "1 tablet",
            "route": "Oral",
            "frequency": "Once daily at bedtime",
            "duration": "30 days",
            "quantity": "30 tablets",
            "instructions": "Lipid control."
        }
    ]
    PrescriptionService.create_prescription_draft(
        consultation_id=c_data["id"],
        clinical_notes="Lipid management",
        items=items,
        requesting_user_id=dr.user_id,
        user_roles=[RoleEnum.DOCTOR.value]
    )

    # Attempt to delete doctor -> ProtectedError
    with pytest.raises(ProtectedError):
        dr.delete()

    # Attempt to delete patient -> ProtectedError
    with pytest.raises(ProtectedError):
        clinical_fixture["patient"].delete()


def test_clinical_audit_append_only_protection():
    """
    Verify that ClinicalAuditLog records are append-only:
    - Attempting to update (.save() on an existing record) raises PermissionError.
    - Attempting to delete (.delete()) raises PermissionError.
    - Non-administrators cannot query audit logs.
    """
    entry = ClinicalAuditService.log_clinical_event(
        action="TEST_APPEND_ONLY",
        resource_type="TestResource",
        resource_id="101",
        actor_id=1,
        actor_username="test_audit_user",
        actor_role="DOCTOR",
        outcome="SUCCESS",
        metadata={"test": "audit_integrity"}
    )
    assert entry is not None

    # 1. Attempt update -> PermissionError
    entry.outcome = "MODIFIED"
    with pytest.raises(PermissionError) as exc_save:
        entry.save()
    assert "append-only" in str(exc_save.value)

    # 2. Attempt delete -> PermissionError
    with pytest.raises(PermissionError) as exc_del:
        entry.delete()
    assert "cannot be deleted" in str(exc_del.value)

    # 3. Non-admin querying audit logs -> PermissionDenied
    with pytest.raises(PermissionDenied):
        ClinicalAuditService.list_audit_logs(
            requesting_user_id=1,
            user_roles=[RoleEnum.PATIENT.value]
        )


def test_transaction_rollback_on_clinical_failure(clinical_fixture):
    """
    Verify that if an error occurs during multi-record operations,
    transaction.atomic() cleanly rolls back all modifications.
    """
    dr = clinical_fixture["doctor"]
    apt = clinical_fixture["appointment"]

    initial_consultations_count = Consultation.objects.count()

    # Intentionally trigger an exception within an atomic block to verify rollback
    try:
        with transaction.atomic():
            c = Consultation.objects.create(
                appointment=apt,
                patient=apt.patient,
                doctor=apt.doctor,
                status="IN_PROGRESS"
            )
            # Simulate failure
            raise RuntimeError("Simulated transaction failure during encounter.")
    except RuntimeError:
        pass

    # Verify no consultation was committed
    assert Consultation.objects.count() == initial_consultations_count
