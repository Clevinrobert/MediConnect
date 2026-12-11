"""
MediConnect Comprehensive End-to-End Test Suite:
Doctor Consultation and Patient Electronic Prescription Workflow
Covering Phases 1 through 10:
- Doctor Appointment Workspace (Triage, Action links, Role validation)
- Patient Clinical Profile & Encounter History (Demographics, Prior Rx, Previous visits)
- Clinical Consultation Lifecycle (Start IN_PROGRESS, Clinical Notes, Diagnosis, Finalize COMPLETED)
- Electronic Prescription Authoring (Multi-item line rows, Generic names, Dosage, Frequency)
- Prescription Issuance Security & Document Generation (SHA-256 protected PDF, RBAC, Immutability)
- Patient Portal Retrieval (Dashboard integration, Prescriptions view, Secure PDF download)
- Anti-IDOR & Authorization Isolation (Cross-patient / Cross-doctor isolation, 403 Forbidden)
- Demo Account Alias & Credential Resolution (dr_smith, doctor_smith)
"""

from datetime import date, time, timedelta
import pytest
from django.test import Client as DjangoTestClient
from django.utils import timezone
from django.contrib.messages import get_messages
from apps.accounts.models import User, Role
from apps.core.models import (
    DoctorProfile,
    PatientProfile,
    Appointment,
    Consultation,
    Prescription,
    PrescriptionItem,
    PrescriptionDocument,
)
from shared.permissions.rbac import RoleEnum
from shared.services.prescription_service import PrescriptionService
from shared.services.prescription_document_service import PrescriptionDocumentService


@pytest.fixture
def workflow_fixture():
    """Provides assigned doctor, patient, secondary doctor, secondary patient, and fresh appointment."""
    dr = DoctorProfile.objects.get(user__username="dr_smith")
    pat = PatientProfile.objects.get(user__username="patient_john")

    # Second doctor for cross-access / anti-IDOR tests
    u_other_dr, _ = User.objects.get_or_create(username="wf_other_dr", email="wf_other_dr@test.org")
    doc_role = Role.objects.get(role_name=RoleEnum.DOCTOR.value)
    u_other_dr.roles.add(doc_role)
    dr_other, _ = DoctorProfile.objects.get_or_create(user=u_other_dr, license_number="WF-DOC-777")

    # Second patient for cross-patient isolation tests
    u_other_pat, _ = User.objects.get_or_create(username="wf_other_pat", email="wf_other_pat@test.org")
    pat_role = Role.objects.get(role_name=RoleEnum.PATIENT.value)
    u_other_pat.roles.add(pat_role)
    pat_other, _ = PatientProfile.objects.get_or_create(
        user=u_other_pat,
        date_of_birth=date(1992, 4, 15),
        gender="F",
        blood_group="A+"
    )

    # Fresh confirmed appointment for dr and pat
    apt_date = date.today() + timedelta(days=1)
    apt = Appointment.objects.create(
        patient=pat,
        doctor=dr,
        appointment_date=apt_date,
        start_time=time(9, 30),
        end_time=time(10, 0),
        status="CONFIRMED",
        reason_for_visit="Severe throat pain, difficulty swallowing, and mild fever."
    )

    yield {
        "doctor": dr,
        "doctor_user": dr.user,
        "other_doctor": dr_other,
        "other_doctor_user": u_other_dr,
        "patient": pat,
        "patient_user": pat.user,
        "other_patient": pat_other,
        "other_patient_user": u_other_pat,
        "appointment": apt,
    }

    # Cleanup created test artifacts
    PrescriptionItem.objects.filter(prescription__consultation__appointment=apt).delete()
    PrescriptionDocument.objects.filter(prescription__consultation__appointment=apt).delete()
    Prescription.objects.filter(consultation__appointment=apt).delete()
    Consultation.objects.filter(appointment=apt).delete()
    apt.delete()


@pytest.mark.django_db
def test_login_alias_support(workflow_fixture):
    """Verify both 'dr_smith' and 'doctor_smith' alias authenticate successfully."""
    client = DjangoTestClient()

    # 1. Standard username dr_smith
    res1 = client.post("/login/", {"username": "dr_smith", "password": "DoctorPassword123!"})
    assert res1.status_code == 302
    assert res1.url == "/doctor/dashboard/"

    client.logout()

    # 2. Alias doctor_smith
    res2 = client.post("/login/", {"username": "doctor_smith", "password": "DoctorPassword123!"})
    assert res2.status_code == 302
    assert res2.url == "/doctor/dashboard/"

    client.logout()

    # 3. Patient login patient_john
    res3 = client.post("/login/", {"username": "patient_john", "password": "PatientPassword123!"})
    assert res3.status_code == 302
    assert res3.url == "/patient/dashboard/"


@pytest.mark.django_db
def test_phase1_doctor_appointment_workspace_triage(workflow_fixture):
    """Phase 1: Doctor dashboard exposes appointment with patient ID, status, and direct consultation action."""
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])

    res = client.get("/doctor/dashboard/")
    assert res.status_code == 200
    html = res.content.decode()

    # Verify action link to consultation workspace
    apt_id = workflow_fixture["appointment"].id
    assert f"/doctor/consultation/{apt_id}/" in html
    assert "Open Patient / Start Consultation" in html or "Resume Consultation Workspace" in html


@pytest.mark.django_db
def test_phase1_unassigned_doctor_access_forbidden(workflow_fixture):
    """Phase 1 & Anti-IDOR: Unassigned doctor cannot open another doctor's patient consultation."""
    client = DjangoTestClient()
    client.force_login(workflow_fixture["other_doctor_user"])

    apt_id = workflow_fixture["appointment"].id
    try:
        res = client.get(f"/doctor/consultation/{apt_id}/")
        assert res.status_code in (403, 302)
    except Exception as e:
        # PermissionDenied raised by view
        assert "Access Denied" in str(e) or "PermissionDenied" in type(e).__name__


@pytest.mark.django_db
def test_phase2_patient_profile_consultation_view(workflow_fixture):
    """Phase 2: Consultation workspace displays patient demographics, medical history, and empty states."""
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])

    apt_id = workflow_fixture["appointment"].id
    res = client.get(f"/doctor/consultation/{apt_id}/")
    assert res.status_code == 200
    html = res.content.decode()

    # Check patient info rendering
    assert "Clinical Consultation Workspace" in html
    assert "Patient Profile" in html
    assert "Previous Consultations" in html
    assert "Existing &amp; Prior Prescriptions" in html or "Existing & Prior Prescriptions" in html


@pytest.mark.django_db
def test_phase3_consultation_lifecycle(workflow_fixture):
    """Phase 3: Start consultation (IN_PROGRESS), save notes/diagnosis, complete consultation (COMPLETED)."""
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])
    apt = workflow_fixture["appointment"]

    # 1. Start consultation
    res_start = client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})
    assert res_start.status_code == 302
    apt.refresh_from_db()
    assert apt.status == "IN_PROGRESS"

    consultation = Consultation.objects.get(appointment=apt)
    assert consultation.status == "IN_PROGRESS"

    # 2. Save clinical draft
    notes_payload = {
        "action": "save_draft",
        "chief_complaint": "Acute pharyngitis with fever",
        "examination_notes": "Tonsils erythematous with follicular exudates. Afebrile on exam.",
        "diagnosis": "Acute Streptococcal Pharyngitis (J02.0)",
        "treatment_plan": "Oral antibiotic therapy and symptomatic hydration.",
    }
    res_save = client.post(f"/doctor/consultation/{apt.id}/", notes_payload)
    assert res_save.status_code == 302

    consultation.refresh_from_db()
    assert consultation.chief_complaint == "Acute pharyngitis with fever"
    assert "Acute Streptococcal Pharyngitis" in consultation.diagnosis

    # 3. Complete consultation
    res_complete = client.post(f"/doctor/consultation/{apt.id}/", {
        "action": "complete_consultation",
        "chief_complaint": consultation.chief_complaint,
        "examination_notes": consultation.examination_notes,
        "diagnosis": consultation.diagnosis,
        "treatment_plan": consultation.treatment_plan,
    })
    assert res_complete.status_code == 302

    consultation.refresh_from_db()
    apt.refresh_from_db()
    assert consultation.status == "COMPLETED"
    assert apt.status == "COMPLETED"


@pytest.mark.django_db
def test_phase4_and_5_electronic_prescription_workflow_and_pdf(workflow_fixture):
    """Phase 4 & 5: Save draft prescription, submit & issue prescription with line items, verify PDF & SHA-256."""
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])
    apt = workflow_fixture["appointment"]

    # Start consultation first
    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    # Issue prescription with multi-item line medications including generic names
    rx_payload = {
        "action": "issue_prescription",
        "clinical_notes": "Take with meals. Complete full 7-day course.",
        "follow_up_date": (date.today() + timedelta(days=7)).isoformat(),
        "medication_name[]": ["Amoxicillin", "Paracetamol"],
        "generic_name[]": ["Amoxicillin Trihydrate", "Acetaminophen"],
        "strength[]": ["500mg", "500mg"],
        "dosage[]": ["1 capsule", "1 tablet"],
        "route[]": ["Oral", "Oral"],
        "frequency[]": ["Three times daily", "Every 6 hours as needed"],
        "duration[]": ["7 days", "3 days"],
        "quantity[]": ["21 capsules", "12 tablets"],
        "instructions[]": ["Take with food", "For fever above 38C"],
    }

    res_issue = client.post(f"/doctor/consultation/{apt.id}/", rx_payload)
    assert res_issue.status_code == 302

    # Verify Prescription in database
    rx = Prescription.objects.get(consultation__appointment=apt)
    assert rx.status == "ISSUED"

    items = list(rx.items.order_by("id"))
    assert len(items) == 2
    assert items[0].medication_name == "Amoxicillin"
    assert items[1].medication_name == "Paracetamol"

    # Verify Document generation and SHA-256
    doc = PrescriptionDocument.objects.get(prescription=rx)
    assert doc.file_checksum_sha256 is not None
    assert len(doc.file_checksum_sha256) == 64
    assert doc.file_path.endswith(".pdf")


@pytest.mark.django_db
def test_empty_dosage_with_strength_rejected(workflow_fixture):
    """
    Safety Hardening: If dosage is blank but strength is supplied, system must reject
    submission rather than silently assuming that strength is the prescribed dosage.
    """
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])
    apt = workflow_fixture["appointment"]

    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    # Clean any prior prescriptions on this apt
    PrescriptionItem.objects.filter(prescription__consultation__appointment=apt).delete()
    PrescriptionDocument.objects.filter(prescription__consultation__appointment=apt).delete()
    Prescription.objects.filter(consultation__appointment=apt).delete()

    rx_payload = {
        "action": "issue_prescription",
        "medication_name[]": ["Amoxicillin"],
        "strength[]": ["500mg"],
        "dosage[]": [""],  # Empty dosage with strength supplied
        "route[]": ["Oral"],
        "frequency[]": ["Three times daily"],
        "duration[]": ["7 days"],
        "quantity[]": ["21 capsules"],
        "instructions[]": ["Take with food"],
    }

    res = client.post(f"/doctor/consultation/{apt.id}/", rx_payload, follow=True)
    assert res.status_code == 200

    # Verify no prescription was created
    assert Prescription.objects.filter(consultation__appointment=apt).count() == 0

    # Verify clear clinical error message in response messages
    messages = list(get_messages(res.wsgi_request))
    message_texts = [str(m.message) for m in messages]
    assert any("missing prescribed dosage" in m.lower() or "cannot be assumed from strength" in m.lower() for m in message_texts)


@pytest.mark.django_db
def test_empty_dosage_and_strength_rejected(workflow_fixture):
    """
    Safety Hardening: If dosage and strength are both missing, reject submission
    with a clear validation message. Never fallback to generic '1 dose'.
    """
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])
    apt = workflow_fixture["appointment"]

    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    # Clean any prior prescriptions on this apt
    PrescriptionItem.objects.filter(prescription__consultation__appointment=apt).delete()
    PrescriptionDocument.objects.filter(prescription__consultation__appointment=apt).delete()
    Prescription.objects.filter(consultation__appointment=apt).delete()

    rx_payload = {
        "action": "issue_prescription",
        "medication_name[]": ["Azithromycin"],
        "strength[]": [""],  # Empty strength
        "dosage[]": [""],    # Empty dosage
        "route[]": ["Oral"],
        "frequency[]": ["Once daily"],
        "duration[]": ["3 days"],
        "quantity[]": ["3 tablets"],
        "instructions[]": ["Take before meals"],
    }

    res = client.post(f"/doctor/consultation/{apt.id}/", rx_payload, follow=True)
    assert res.status_code == 200

    # Verify no prescription was created
    assert Prescription.objects.filter(consultation__appointment=apt).count() == 0

    messages = list(get_messages(res.wsgi_request))
    message_texts = [str(m.message) for m in messages]
    assert any("missing required dosage" in m.lower() for m in message_texts)


@pytest.mark.django_db
def test_valid_explicit_dosage_submission_succeeds(workflow_fixture):
    """
    Safety Hardening: When doctor explicitly specifies prescribed dosage,
    prescription issues successfully with complete audit and document integrity.
    """
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])
    apt = workflow_fixture["appointment"]

    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    PrescriptionItem.objects.filter(prescription__consultation__appointment=apt).delete()
    PrescriptionDocument.objects.filter(prescription__consultation__appointment=apt).delete()
    Prescription.objects.filter(consultation__appointment=apt).delete()

    rx_payload = {
        "action": "issue_prescription",
        "medication_name[]": ["Ciprofloxacin"],
        "strength[]": ["500mg"],
        "dosage[]": ["1 tablet (500mg)"],  # Explicit confirmed dosage
        "route[]": ["Oral"],
        "frequency[]": ["Twice daily"],
        "duration[]": ["5 days"],
        "quantity[]": ["10 tablets"],
        "instructions[]": ["Drink plenty of fluids"],
    }

    res = client.post(f"/doctor/consultation/{apt.id}/", rx_payload, follow=True)
    assert res.status_code == 200

    rx = Prescription.objects.get(consultation__appointment=apt)
    assert rx.status == "ISSUED"
    item = rx.items.first()
    assert item.medication_name == "Ciprofloxacin"
    assert item.dosage == "1 tablet (500mg)"
    assert item.strength == "500mg"


@pytest.mark.django_db
def test_duplicate_prescription_submission_prevented(workflow_fixture):
    """
    Safety Hardening: Repeated form submissions or browser retries must not
    create duplicate prescriptions on the same consultation encounter.
    """
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])
    apt = workflow_fixture["appointment"]

    client.post(f"/doctor/consultation/{apt.id}/", {"action": "start"})

    PrescriptionItem.objects.filter(prescription__consultation__appointment=apt).delete()
    PrescriptionDocument.objects.filter(prescription__consultation__appointment=apt).delete()
    Prescription.objects.filter(consultation__appointment=apt).delete()

    rx_payload = {
        "action": "issue_prescription",
        "medication_name[]": ["Metformin"],
        "strength[]": ["850mg"],
        "dosage[]": ["1 tablet"],
        "route[]": ["Oral"],
        "frequency[]": ["Twice daily with meals"],
        "duration[]": ["30 days"],
        "quantity[]": ["60 tablets"],
        "instructions[]": ["Take with food"],
    }

    # 1. First submission: succeeds and issues prescription
    res1 = client.post(f"/doctor/consultation/{apt.id}/", rx_payload, follow=True)
    assert res1.status_code == 200
    assert Prescription.objects.filter(consultation__appointment=apt, status="ISSUED").count() == 1

    first_rx = Prescription.objects.get(consultation__appointment=apt, status="ISSUED")
    initial_rx_id = first_rx.id
    initial_rx_num = first_rx.prescription_number

    # 2. Second submission (duplicate retry/refresh): must NOT create a duplicate
    res2 = client.post(f"/doctor/consultation/{apt.id}/", rx_payload, follow=True)
    assert res2.status_code == 200

    # Ensure count remains exactly 1
    assert Prescription.objects.filter(consultation__appointment=apt).count() == 1
    current_rx = Prescription.objects.get(consultation__appointment=apt)
    assert current_rx.id == initial_rx_id
    assert current_rx.prescription_number == initial_rx_num

    # Informative duplicate prevention message shown
    messages = list(get_messages(res2.wsgi_request))
    message_texts = [str(m.message) for m in messages]
    assert any("already been issued" in m.lower() or "duplicate" in m.lower() for m in message_texts)


@pytest.mark.django_db
def test_legitimate_separate_prescriptions_for_different_consultations(workflow_fixture):
    """
    Safety Hardening: Distinct consultations must legitimately receive distinct
    prescriptions without interfering with each other.
    """
    client = DjangoTestClient()
    client.force_login(workflow_fixture["doctor_user"])
    dr = workflow_fixture["doctor"]
    pat = workflow_fixture["patient"]

    # Encounter 1
    apt1 = workflow_fixture["appointment"]
    c1, _ = Consultation.objects.get_or_create(appointment=apt1, defaults={"doctor": dr, "patient": pat, "status": "IN_PROGRESS"})
    PrescriptionItem.objects.filter(prescription__consultation=c1).delete()
    PrescriptionDocument.objects.filter(prescription__consultation=c1).delete()
    Prescription.objects.filter(consultation=c1).delete()

    rx1_data = PrescriptionService.create_prescription_draft(
        consultation_id=c1.id,
        clinical_notes="Encounter 1 Rx",
        items=[{"medication_name": "Ibuprofen", "dosage": "400mg", "route": "Oral", "frequency": "TDS", "duration": "3 days", "quantity": "9 tablets"}],
        requesting_user_id=dr.user_id,
        user_roles=["DOCTOR"]
    )
    PrescriptionService.issue_prescription(prescription_id=rx1_data["id"], requesting_user_id=dr.user_id, user_roles=["DOCTOR"])

    # Encounter 2 (separate appointment)
    from apps.core.models import Appointment
    apt2 = Appointment.objects.create(
        patient=pat,
        doctor=dr,
        appointment_date=date.today() + timedelta(days=14),
        start_time="10:00:00",
        end_time="10:30:00",
        status="CONFIRMED",
        reason_for_visit="Follow-up consultation"
    )
    c2 = Consultation.objects.create(appointment=apt2, doctor=dr, patient=pat, status="IN_PROGRESS")

    rx2_data = PrescriptionService.create_prescription_draft(
        consultation_id=c2.id,
        clinical_notes="Encounter 2 Rx",
        items=[{"medication_name": "Lisinopril", "dosage": "10mg", "route": "Oral", "frequency": "Once daily", "duration": "30 days", "quantity": "30 tablets"}],
        requesting_user_id=dr.user_id,
        user_roles=["DOCTOR"]
    )
    PrescriptionService.issue_prescription(prescription_id=rx2_data["id"], requesting_user_id=dr.user_id, user_roles=["DOCTOR"])

    # Verify both legitimate prescriptions exist independently
    rx1 = Prescription.objects.get(id=rx1_data["id"])
    rx2 = Prescription.objects.get(id=rx2_data["id"])

    assert rx1.consultation_id == c1.id
    assert rx2.consultation_id == c2.id
    assert rx1.prescription_number != rx2.prescription_number
    assert rx1.status == "ISSUED"
    assert rx2.status == "ISSUED"


@pytest.mark.django_db
def test_prescription_auditability_and_immutability(workflow_fixture):
    """
    Safety Hardening: Verify prescription audit metadata (ID, patient, doctor,
    consultation, timestamps, status), immutability once ISSUED, and auditable cancellation.
    """
    dr = workflow_fixture["doctor"]
    pat = workflow_fixture["patient"]
    apt = workflow_fixture["appointment"]

    c, _ = Consultation.objects.get_or_create(appointment=apt, defaults={"doctor": dr, "patient": pat, "status": "IN_PROGRESS"})
    PrescriptionItem.objects.filter(prescription__consultation=c).delete()
    PrescriptionDocument.objects.filter(prescription__consultation=c).delete()
    Prescription.objects.filter(consultation=c).delete()

    rx_data = PrescriptionService.create_prescription_draft(
        consultation_id=c.id,
        clinical_notes="Initial diagnostic evaluation",
        items=[{"medication_name": "Omeprazole", "dosage": "20mg", "route": "Oral", "frequency": "Once daily", "duration": "14 days", "quantity": "14 capsules"}],
        requesting_user_id=dr.user_id,
        user_roles=["DOCTOR"]
    )
    issued_data = PrescriptionService.issue_prescription(prescription_id=rx_data["id"], requesting_user_id=dr.user_id, user_roles=["DOCTOR"])

    rx = Prescription.objects.get(id=issued_data["id"])

    # 1. Audit Metadata Checks
    assert rx.id is not None
    assert rx.patient_id == pat.id
    assert rx.doctor_id == dr.id
    assert rx.consultation_id == c.id
    assert rx.created_at is not None
    assert rx.issued_at is not None
    assert rx.status == "ISSUED"

    # 2. Immutability Check: Modifying issued prescription must raise ValueError
    with pytest.raises(ValueError) as excinfo:
        PrescriptionService.update_prescription_draft(
            prescription_id=rx.id,
            clinical_notes="Illegal post-issuance modification",
            items=[{"medication_name": "Omeprazole", "dosage": "40mg", "route": "Oral", "frequency": "BD", "duration": "7 days", "quantity": "14"}],
            requesting_user_id=dr.user_id,
            user_roles=["DOCTOR"]
        )
    assert "immutable" in str(excinfo.value).lower()

    # 3. Auditable Cancellation Workflow: Original record preserved with reason and timestamp
    cancelled = PrescriptionService.cancel_prescription(
        prescription_id=rx.id,
        reason="Patient reported hypersensitivity to PPI",
        requesting_user_id=dr.user_id,
        user_roles=["DOCTOR"]
    )
    rx.refresh_from_db()
    assert rx.status == "CANCELLED"
    assert rx.cancellation_reason == "Patient reported hypersensitivity to PPI"
    assert rx.cancelled_at is not None
    assert rx.cancelled_by_id == dr.user_id
    assert rx.items.count() == 1  # Original items preserved!


@pytest.mark.django_db
def test_phase6_patient_portal_view_and_secure_download(workflow_fixture):
    """Phase 6: Patient logs in, views issued prescription on dashboard and prescriptions list, downloads verified PDF."""
    apt = workflow_fixture["appointment"]
    dr = workflow_fixture["doctor"]
    pat = workflow_fixture["patient"]

    # Create consultation and issue prescription
    consultation = Consultation.objects.create(
        appointment=apt,
        doctor=dr,
        patient=pat,
        status="IN_PROGRESS"
    )
    rx_data = PrescriptionService.create_prescription_draft(
        consultation_id=consultation.id,
        clinical_notes="Hydrate and avoid acidic drinks.",
        items=[
            {
                "medication_name": "Clarithromycin",
                "strength": "500mg",
                "dosage": "1 tablet (500mg)",
                "route": "Oral",
                "frequency": "Twice daily",
                "duration": "7 days",
                "quantity": "14 tablets",
                "instructions": "Take after meals."
            }
        ],
        requesting_user_id=dr.user_id,
        user_roles=["DOCTOR"]
    )
    rx_id = rx_data["id"]
    PrescriptionService.issue_prescription(prescription_id=rx_id, requesting_user_id=dr.user_id, user_roles=["DOCTOR"])

    # 1. Patient logs in and visits dashboard
    client = DjangoTestClient()
    client.force_login(workflow_fixture["patient_user"])

    res_dash = client.get("/patient/dashboard/")
    assert res_dash.status_code == 200
    html_dash = res_dash.content.decode()
    assert "Patient Portal" in html_dash or "My Prescriptions" in html_dash

    # 2. Patient visits /patient/prescriptions/
    res_rx_list = client.get("/patient/prescriptions/")
    assert res_rx_list.status_code == 200
    html_list = res_rx_list.content.decode()
    assert "Clarithromycin" in html_list
    assert f"/patient/prescriptions/{rx_id}/download/" in html_list

    # 3. Patient downloads official PDF
    res_download = client.get(f"/patient/prescriptions/{rx_id}/download/")
    assert res_download.status_code == 200
    assert res_download["Content-Type"] == "application/pdf"
    assert "attachment" in res_download["Content-Disposition"]
    binary_content = b"".join(res_download.streaming_content) if hasattr(res_download, "streaming_content") else res_download.content
    assert len(binary_content) > 500  # Valid non-empty PDF binary
    assert binary_content.startswith(b"%PDF")


@pytest.mark.django_db
def test_phase6_anti_idor_cross_patient_download_blocked(workflow_fixture):
    """Phase 6 & Security: Unauthorized patient cannot download another patient's prescription."""
    apt = workflow_fixture["appointment"]
    dr = workflow_fixture["doctor"]
    pat = workflow_fixture["patient"]

    consultation = Consultation.objects.create(
        appointment=apt,
        doctor=dr,
        patient=pat,
        status="IN_PROGRESS"
    )
    rx_data = PrescriptionService.create_prescription_draft(
        consultation_id=consultation.id,
        clinical_notes="Migraine acute relief.",
        items=[{"medication_name": "Sumatriptan", "dosage": "50mg", "route": "Oral", "frequency": "Stat", "duration": "1 day", "quantity": "2 tablets"}],
        requesting_user_id=dr.user_id,
        user_roles=["DOCTOR"]
    )
    rx_id = rx_data["id"]
    PrescriptionService.issue_prescription(prescription_id=rx_id, requesting_user_id=dr.user_id, user_roles=["DOCTOR"])

    # Secondary patient logs in
    client = DjangoTestClient()
    client.force_login(workflow_fixture["other_patient_user"])

    # Attempt to download patient_john's prescription
    try:
        res_blocked = client.get(f"/patient/prescriptions/{rx_id}/download/")
        assert res_blocked.status_code in (403, 404)
    except Exception as e:
        assert "Access Denied" in str(e) or "PermissionDenied" in type(e).__name__
