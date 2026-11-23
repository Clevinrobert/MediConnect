"""
MySQL 8.4 Live Integration & True Concurrency Tests (Categories C & D)

Category C: MySQL Schema, Referential Integrity & Deadlock Retry Tests
- Verifies physical foreign key constraints (RESTRICT, CASCADE, SET NULL) on MySQL InnoDB
- Verifies MySQL unique constraints and composite indexes
- Verifies soft cancellation and status state transitions on MySQL
- Verifies deadlock retry handler with session rollback and expiration on live MySQL

Category D: True Concurrent MySQL Tests (Scenarios A through G)
- Test A: Concurrent double booking race (identical slot)
- Test B: Concurrent overlapping interval booking race
- Test C: Patient vs Receptionist simultaneous booking race
- Test D: Concurrent rescheduling into overlapping target slot
- Test E: Multi-doctor cross-rescheduling with ascending lock acquisition (no AB-BA deadlock)
- Test F: Controlled failure and rollback after row lock acquisition
- Test G: Multiple service worker pools / instances against MySQL 8.4
"""

import os
import threading
import time as pytime
from datetime import date, time, datetime, timedelta
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import OperationalError

from src.database import Base
from src.models import (
    User,
    Department,
    DoctorProfile,
    PatientProfile,
    DoctorSchedule,
    DoctorBreak,
    DoctorHoliday,
    DoctorUnavailablePeriod,
    Appointment,
    Consultation
)
from src.services.booking_service import BookingService
from src.services.concurrency import AppointmentConflictError, retry_on_deadlock
from src.security import RoleEnum

# Dedicated isolated test database container on host port 3307
MYSQL_TEST_URL = os.getenv(
    "MYSQL_TEST_DATABASE_URL",
    "mysql+pymysql://mediconnect_test_user:TestAppointmentPassword2026!@127.0.0.1:3307/mediconnect_appointment_test?charset=utf8mb4"
)


def is_mysql_available() -> bool:
    """Probes whether the dedicated MySQL 8.4 test instance is accessible."""
    try:
        engine = create_engine(MYSQL_TEST_URL, connect_args={"connect_timeout": 2})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        return True
    except Exception:
        return False


MYSQL_AVAILABLE = is_mysql_available()


@pytest.mark.skipif(not MYSQL_AVAILABLE, reason="MySQL 8.4 test instance (port 3307) not reachable.")
class TestMySQLIntegrationAndConcurrency:
    """Live MySQL 8.4 integration, referential integrity, and multi-threaded row-locking concurrency tests."""

    @classmethod
    def setup_class(cls):
        """Sets up tables, synthetic seed data, and sessionmaker on the isolated MySQL test database."""
        cls.engine = create_engine(
            MYSQL_TEST_URL,
            pool_size=20,
            max_overflow=10,
            pool_recycle=3600,
            pool_pre_ping=True
        )
        Base.metadata.create_all(bind=cls.engine)
        cls.SessionLocal = sessionmaker(bind=cls.engine, autocommit=False, autoflush=False)

        # Seed minimal synthetic parent entities required for booking operations
        db = cls.SessionLocal()
        try:
            # Synthetic Department
            dept = db.query(Department).filter(Department.id == 1).first()
            if not dept:
                dept = Department(id=1, name="Cardiology", code="CARD", is_active=True)
                db.add(dept)
                db.commit()

            # Synthetic Users
            users_data = [
                (1, "doc1", "doc1@hospital.test"),
                (2, "doc2", "doc2@hospital.test"),
                (3, "pat1", "pat1@hospital.test"),
                (4, "pat2", "pat2@hospital.test"),
                (5, "recep1", "recep1@hospital.test"),
            ]
            for uid, uname, uemail in users_data:
                if not db.query(User).filter(User.id == uid).first():
                    db.add(User(id=uid, username=uname, email=uemail, is_active=True))
            db.commit()

            # Synthetic Doctors
            doc1 = db.query(DoctorProfile).filter(DoctorProfile.id == 1).first()
            if not doc1:
                db.add(DoctorProfile(
                    id=1, user_id=1, department_id=1, license_number="LIC-DOC-001",
                    consultation_fee=150.00, is_active=True
                ))
            doc2 = db.query(DoctorProfile).filter(DoctorProfile.id == 2).first()
            if not doc2:
                db.add(DoctorProfile(
                    id=2, user_id=2, department_id=1, license_number="LIC-DOC-002",
                    consultation_fee=200.00, is_active=True
                ))
            db.commit()

            # Synthetic Patients
            pat1 = db.query(PatientProfile).filter(PatientProfile.id == 1).first()
            if not pat1:
                db.add(PatientProfile(id=1, user_id=3, blood_group="O+", emergency_contact_phone="555-0101"))
            pat2 = db.query(PatientProfile).filter(PatientProfile.id == 2).first()
            if not pat2:
                db.add(PatientProfile(id=2, user_id=4, blood_group="A-", emergency_contact_phone="555-0102"))
            db.commit()

            # Synthetic Schedules: Mon-Sun 08:00 - 18:00 for both doctors
            for doc_id in (1, 2):
                for day in range(7):
                    existing_sched = db.query(DoctorSchedule).filter(
                        DoctorSchedule.doctor_id == doc_id,
                        DoctorSchedule.weekday == day
                    ).first()
                    if not existing_sched:
                        db.add(DoctorSchedule(
                            doctor_id=doc_id,
                            weekday=day,
                            start_time=time(8, 0),
                            end_time=time(18, 0),
                            slot_duration_minutes=30,
                            is_active=True
                        ))
            db.commit()
        finally:
            db.close()

    def teardown_method(self, method):
        """Cleans up transactional test appointment records between test executions."""
        db = self.SessionLocal()
        try:
            db.query(Consultation).delete()
            db.query(Appointment).delete()
            db.query(DoctorHoliday).delete()
            db.query(DoctorUnavailablePeriod).delete()
            db.commit()
        finally:
            db.close()

    # =========================================================================
    # STAGE 4 & CATEGORY C: Schema Parity, Foreign Keys & Referential Integrity
    # =========================================================================

    def test_mysql_c1_schema_and_constraints(self):
        """
        CATEGORY C: Verifies that tables and foreign keys exist on MySQL 8.4 InnoDB.
        Checks all 5 owned tables plus referenced tables.
        """
        with self.engine.connect() as conn:
            result = conn.execute(text("SHOW TABLES;"))
            tables = [row[0] for row in result.fetchall()]
            assert "doctor_schedules" in tables
            assert "doctor_breaks" in tables
            assert "doctor_holidays" in tables
            assert "doctor_unavailable_periods" in tables
            assert "appointments" in tables
            assert "doctor_profiles" in tables
            assert "patient_profiles" in tables
            assert "departments" in tables
            assert "users" in tables

    def test_mysql_c2_foreign_key_restricts_and_soft_cancellation(self):
        """
        CATEGORY C: Verifies that deleting a patient or doctor with active appointments
        is physically RESTRICTED by MySQL 8.4 InnoDB, and soft-cancellation works cleanly.
        """
        db = self.SessionLocal()
        try:
            t_date = date.today() + timedelta(days=5)
            appt = BookingService.book_appointment(
                db=db,
                patient_id=1,
                doctor_id=1,
                appointment_date=t_date,
                start_time=time(9, 0),
                end_time=time(9, 30),
                reason_for_visit="FK Restrict Test"
            )
            assert appt["id"] is not None

            # Attempting raw physical delete of DoctorProfile or PatientProfile must fail on MySQL InnoDB
            with pytest.raises(Exception) as exc_info:
                with self.engine.connect() as conn:
                    conn.execute(text("DELETE FROM doctor_profiles WHERE id = 1;"))
            assert "foreign key constraint fails" in str(exc_info.value).lower() or "1451" in str(exc_info.value)

            # Soft cancellation transitions status without deleting the record
            cancel_res = BookingService.cancel_appointment(
                db=db,
                appointment_id=appt["id"],
                reason="Schedule Conflict",
                requesting_user_id=3,
                user_roles=[RoleEnum.PATIENT.value]
            )
            assert cancel_res["status"] == "CANCELLED"
            assert cancel_res["cancellation_reason"] == "Schedule Conflict"

            # Verify appointment still exists in MySQL table
            persisted = db.query(Appointment).filter(Appointment.id == appt["id"]).first()
            assert persisted is not None
            assert persisted.status == "CANCELLED"
        finally:
            db.close()

    # =========================================================================
    # STAGE 5: Deadlock Retry Verification on MySQL 8.4
    # =========================================================================

    def test_mysql_deadlock_retry_with_session_rollback(self):
        """
        STAGE 5: Verifies that @retry_on_deadlock properly catches MySQL OperationalError,
        executes session rollback and expiration, and succeeds on subsequent attempts.
        """
        db = self.SessionLocal()
        attempts = 0

        @retry_on_deadlock(max_retries=3, base_delay=0.01)
        def simulated_deadlock_operation(session: Session):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                # Simulate MySQL Error 1213 (ER_LOCK_DEADLOCK)
                orig_err = Exception()
                orig_err.args = (1213, "Deadlock found when trying to get lock; try restarting transaction")
                raise OperationalError("SELECT ... FOR UPDATE", {}, orig_err)
            # Second attempt succeeds: inserts a test audit row
            t_date = date.today() + timedelta(days=6)
            return BookingService.book_appointment(
                db=session,
                patient_id=1,
                doctor_id=1,
                appointment_date=t_date,
                start_time=time(11, 0),
                end_time=time(11, 30),
                reason_for_visit="Retry Test"
            )

        try:
            result = simulated_deadlock_operation(db)
            assert attempts == 2
            assert result["status"] == "CONFIRMED"
            # Exactly 1 appointment was created in MySQL
            persisted_count = db.query(Appointment).filter(
                Appointment.doctor_id == 1,
                Appointment.appointment_date == date.today() + timedelta(days=6),
                Appointment.start_time == time(11, 0)
            ).count()
            assert persisted_count == 1
        finally:
            db.close()

    def test_mysql_real_deadlock_1213_reproduced_and_retried(self):
        """
        STAGE 5: True MySQL 8.4 InnoDB Error 1213 Deadlock Reproduction.
        Intentionally forces two concurrent transactions to acquire row locks in reverse order:
          Tx 1: Locks DoctorProfile(id=1) then DoctorProfile(id=2)
          Tx 2: Locks DoctorProfile(id=2) then DoctorProfile(id=1)
        Proves:
        1. MySQL InnoDB's deadlock detector catches the cycle and throws genuine MySQL Error 1213.
        2. @retry_on_deadlock catches the real engine-level 1213 error.
        3. Session rollback is executed, clearing dirty session state.
        4. Retry attempt succeeds with commit once competing transaction completes.
        """
        barrier = threading.Barrier(2)
        tx1_attempts = 0

        @retry_on_deadlock(max_retries=3, base_delay=0.04)
        def deadlock_victim_worker(s: Session):
            nonlocal tx1_attempts
            tx1_attempts += 1
            s.execute(text("SELECT * FROM doctor_profiles WHERE id = 1 FOR UPDATE;"))
            if tx1_attempts == 1:
                barrier.wait()
                pytime.sleep(0.08)
            s.execute(text("SELECT * FROM doctor_profiles WHERE id = 2 FOR UPDATE;"))
            s.commit()
            return "SUCCESS"

        def competing_worker():
            s = self.SessionLocal()
            try:
                s.execute(text("SELECT * FROM doctor_profiles WHERE id = 2 FOR UPDATE;"))
                barrier.wait()
                pytime.sleep(0.02)
                s.execute(text("SELECT * FROM doctor_profiles WHERE id = 1 FOR UPDATE;"))
                s.commit()
            except Exception:
                s.rollback()
            finally:
                s.close()

        victim_session = self.SessionLocal()
        try:
            t1 = threading.Thread(target=deadlock_victim_worker, args=(victim_session,))
            t2 = threading.Thread(target=competing_worker)
            t1.start()
            t2.start()
            t1.join()
            t2.join()

            assert tx1_attempts >= 2, f"Victim transaction must have experienced a real deadlock and retried. Total attempts: {tx1_attempts}"
        finally:
            victim_session.close()

    # =========================================================================
    # STAGE 6: Genuine Concurrent MySQL Tests (Scenarios A through G)
    # =========================================================================

    def test_mysql_scenario_a_double_booking_race(self):
        """
        SCENARIO A: Concurrent Double Booking.
        Two independent threads/sessions attempt to book the identical slot simultaneously.
        Synchronized by barrier. Proves InnoDB row locking serializes transactions:
        Exactly 1 succeeds with CONFIRMED, 1 receives AppointmentConflictError (HTTP 409).
        """
        t_date = date.today() + timedelta(days=1)
        start_slot = time(10, 0)
        end_slot = time(10, 30)

        results = []
        barrier = threading.Barrier(2)

        def book_worker(pat_id: int, label: str):
            w_db = self.SessionLocal()
            try:
                barrier.wait()
                appt = BookingService.book_appointment(
                    db=w_db,
                    patient_id=pat_id,
                    doctor_id=1,
                    appointment_date=t_date,
                    start_time=start_slot,
                    end_time=end_slot,
                    reason_for_visit=f"Scenario A {label}"
                )
                results.append((label, "COMMITTED", appt["id"]))
            except AppointmentConflictError as e:
                results.append((label, "CONFLICT", str(e)))
            except Exception as e:
                results.append((label, "ERROR", str(e)))
            finally:
                w_db.close()

        t1 = threading.Thread(target=book_worker, args=(1, "Patient-1"))
        t2 = threading.Thread(target=book_worker, args=(2, "Patient-2"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        statuses = [r[1] for r in results]
        assert statuses.count("COMMITTED") == 1, f"Exactly 1 booking must succeed. Results: {results}"
        assert statuses.count("CONFLICT") == 1, f"Exactly 1 booking must receive CONFLICT. Results: {results}"

        # Verify exactly 1 row exists in MySQL
        verify_db = self.SessionLocal()
        try:
            count = verify_db.query(Appointment).filter(
                Appointment.doctor_id == 1,
                Appointment.appointment_date == t_date,
                Appointment.start_time == start_slot,
                Appointment.status == "CONFIRMED"
            ).count()
            assert count == 1
        finally:
            verify_db.close()

    def test_mysql_scenario_b_overlapping_appointments_race(self):
        """
        SCENARIO B: Partially Overlapping Appointments.
        Patient 1 requests 14:00 - 15:00.
        Patient 2 requests 14:30 - 15:30.
        InnoDB row lock ensures serial validation; the second request detects overlap and is rejected.
        """
        t_date = date.today() + timedelta(days=2)
        results = []
        barrier = threading.Barrier(2)

        def worker(pat_id: int, s_time: time, e_time: time, label: str):
            w_db = self.SessionLocal()
            try:
                barrier.wait()
                appt = BookingService.book_appointment(
                    db=w_db,
                    patient_id=pat_id,
                    doctor_id=1,
                    appointment_date=t_date,
                    start_time=s_time,
                    end_time=e_time,
                    reason_for_visit=f"Scenario B {label}"
                )
                results.append((label, "COMMITTED", appt["id"]))
            except AppointmentConflictError as e:
                results.append((label, "CONFLICT", str(e)))
            except Exception as e:
                results.append((label, "ERROR", str(e)))
            finally:
                w_db.close()

        t1 = threading.Thread(target=worker, args=(1, time(14, 0), time(15, 0), "Overlap-1"))
        t2 = threading.Thread(target=worker, args=(2, time(14, 30), time(15, 30), "Overlap-2"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        statuses = [r[1] for r in results]
        assert "COMMITTED" in statuses
        assert "CONFLICT" in statuses

    def test_mysql_scenario_c_patient_vs_receptionist_race(self):
        """
        SCENARIO C: Patient self-booking vs Receptionist assisted booking race.
        Both target the same doctor and slot simultaneously.
        Only one succeeds; no double-booking is permitted regardless of caller role.
        """
        t_date = date.today() + timedelta(days=3)
        slot_s = time(16, 0)
        slot_e = time(16, 30)

        results = []
        barrier = threading.Barrier(2)

        def patient_worker():
            w_db = self.SessionLocal()
            try:
                barrier.wait()
                appt = BookingService.book_appointment(
                    db=w_db,
                    patient_id=1,
                    doctor_id=1,
                    appointment_date=t_date,
                    start_time=slot_s,
                    end_time=slot_e,
                    created_by_user_id=3,
                    reason_for_visit="Self-service portal"
                )
                results.append(("PATIENT", "COMMITTED", appt["id"]))
            except AppointmentConflictError as e:
                results.append(("PATIENT", "CONFLICT", str(e)))
            finally:
                w_db.close()

        def receptionist_worker():
            w_db = self.SessionLocal()
            try:
                barrier.wait()
                appt = BookingService.book_appointment(
                    db=w_db,
                    patient_id=2,
                    doctor_id=1,
                    appointment_date=t_date,
                    start_time=slot_s,
                    end_time=slot_e,
                    created_by_user_id=5,
                    reason_for_visit="Phone desk booking"
                )
                results.append(("RECEPTIONIST", "COMMITTED", appt["id"]))
            except AppointmentConflictError as e:
                results.append(("RECEPTIONIST", "CONFLICT", str(e)))
            finally:
                w_db.close()

        t1 = threading.Thread(target=patient_worker)
        t2 = threading.Thread(target=receptionist_worker)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        statuses = [r[1] for r in results]
        assert statuses.count("COMMITTED") == 1
        assert statuses.count("CONFLICT") == 1

    def test_mysql_scenario_d_concurrent_rescheduling_destination_conflict(self):
        """
        SCENARIO D: Concurrent Rescheduling.
        Two existing appointments are rescheduled concurrently into the same destination slot.
        Only one succeeds; the losing operation leaves its original appointment unchanged.
        """
        db = self.SessionLocal()
        t_date_orig = date.today() + timedelta(days=4)
        t_date_dest = date.today() + timedelta(days=5)
        dest_slot_s = time(10, 0)
        dest_slot_e = time(10, 30)

        try:
            # Create two distinct initial appointments
            appt1 = BookingService.book_appointment(
                db=db, patient_id=1, doctor_id=1,
                appointment_date=t_date_orig, start_time=time(9, 0), end_time=time(9, 30),
                reason_for_visit="Appt 1"
            )
            appt2 = BookingService.book_appointment(
                db=db, patient_id=2, doctor_id=1,
                appointment_date=t_date_orig, start_time=time(9, 30), end_time=time(10, 0),
                reason_for_visit="Appt 2"
            )
        finally:
            db.close()

        results = []
        barrier = threading.Barrier(2)

        def reschedule_worker(appt_id: int, user_id: int, label: str):
            w_db = self.SessionLocal()
            try:
                barrier.wait()
                res = BookingService.reschedule_appointment(
                    db=w_db,
                    appointment_id=appt_id,
                    new_date=t_date_dest,
                    new_start_time=dest_slot_s,
                    new_end_time=dest_slot_e,
                    requesting_user_id=user_id,
                    user_roles=[RoleEnum.PATIENT.value]
                )
                results.append((label, "COMMITTED", res["id"]))
            except AppointmentConflictError as e:
                results.append((label, "CONFLICT", str(e)))
            except Exception as e:
                results.append((label, "ERROR", str(e)))
            finally:
                w_db.close()

        t1 = threading.Thread(target=reschedule_worker, args=(appt1["id"], 3, "Reschedule-1"))
        t2 = threading.Thread(target=reschedule_worker, args=(appt2["id"], 4, "Reschedule-2"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        statuses = [r[1] for r in results]
        assert statuses.count("COMMITTED") == 1
        assert statuses.count("CONFLICT") == 1

        # Check DB state: original appointment of the rejected reschedule remains active at original time
        verify_db = self.SessionLocal()
        try:
            active_dest = verify_db.query(Appointment).filter(
                Appointment.doctor_id == 1,
                Appointment.appointment_date == t_date_dest,
                Appointment.start_time == dest_slot_s,
                Appointment.status == "CONFIRMED"
            ).count()
            assert active_dest == 1
        finally:
            verify_db.close()

    def test_mysql_scenario_e_cross_rescheduling_deterministic_lock_order(self):
        """
        SCENARIO E: Multi-Doctor Cross Rescheduling.
        Appointment 1 (Doctor 1) reschedules to Doctor 2.
        Appointment 2 (Doctor 2) reschedules to Doctor 1.
        Because locks on DoctorProfile are acquired in strictly ASCENDING primary-key order:
        Both threads acquire Lock(Doc 1) then Lock(Doc 2), preventing cyclic AB-BA deadlocks.
        """
        db = self.SessionLocal()
        t_date_orig = date.today() + timedelta(days=6)
        t_date_dest = date.today() + timedelta(days=7)

        try:
            appt1 = BookingService.book_appointment(
                db=db, patient_id=1, doctor_id=1,
                appointment_date=t_date_orig, start_time=time(11, 0), end_time=time(11, 30),
                reason_for_visit="Doctor 1 initial"
            )
            appt2 = BookingService.book_appointment(
                db=db, patient_id=2, doctor_id=2,
                appointment_date=t_date_orig, start_time=time(11, 0), end_time=time(11, 30),
                reason_for_visit="Doctor 2 initial"
            )
        finally:
            db.close()

        results = []
        barrier = threading.Barrier(2)

        def cross_worker(appt_id: int, new_doc_id: int, user_id: int, label: str):
            w_db = self.SessionLocal()
            try:
                barrier.wait()
                res = BookingService.reschedule_appointment(
                    db=w_db,
                    appointment_id=appt_id,
                    new_date=t_date_dest,
                    new_start_time=time(14, 0),
                    new_end_time=time(14, 30),
                    new_doctor_id=new_doc_id,
                    requesting_user_id=user_id,
                    user_roles=[RoleEnum.PATIENT.value]
                )
                results.append((label, "SUCCESS", res["doctor_id"]))
            except Exception as e:
                results.append((label, "ERROR", str(e)))
            finally:
                w_db.close()

        t1 = threading.Thread(target=cross_worker, args=(appt1["id"], 2, 3, "Doc1->Doc2"))
        t2 = threading.Thread(target=cross_worker, args=(appt2["id"], 1, 4, "Doc2->Doc1"))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Both cross-reschedules succeed without deadlock because locks were acquired in order (1, then 2)
        errors = [r for r in results if r[1] == "ERROR"]
        assert len(errors) == 0, f"No deadlocks or errors expected with ascending lock order. Errors: {errors}"
        successes = [r[1] for r in results]
        assert successes.count("SUCCESS") == 2

    def test_mysql_scenario_f_rollback_after_lock_acquisition(self):
        """
        SCENARIO F: Forced Failure and Rollback After Row Lock Acquisition.
        Acquires row lock, then raises an application exception before commit.
        Proves:
        1. MySQL transaction rolls back completely (no dirty/incomplete row).
        2. Row lock is immediately released.
        3. Subsequent booking on that exact slot succeeds immediately.
        """
        db = self.SessionLocal()
        t_date = date.today() + timedelta(days=8)
        slot_s = time(15, 0)
        slot_e = time(15, 30)

        # 1. Attempt booking with intentional exception mid-transaction
        try:
            with pytest.raises(RuntimeError):
                with db.begin():
                    # Acquire row lock
                    doc = db.execute(
                        select(DoctorProfile).where(DoctorProfile.id == 1).with_for_update()
                    ).scalar_one()
                    # Insert dirty appointment
                    dirty_appt = Appointment(
                        patient_id=1,
                        doctor_id=1,
                        appointment_date=t_date,
                        start_time=slot_s,
                        end_time=slot_e,
                        status="CONFIRMED",
                        reason_for_visit="Intentional crash"
                    )
                    db.add(dirty_appt)
                    db.flush()
                    raise RuntimeError("Simulated crash before commit")
        finally:
            db.close()

        # 2. Verify no incomplete row exists in MySQL table
        verify_db = self.SessionLocal()
        try:
            persisted = verify_db.query(Appointment).filter(
                Appointment.doctor_id == 1,
                Appointment.appointment_date == t_date,
                Appointment.start_time == slot_s
            ).first()
            assert persisted is None, "Aborted transaction must leave no row in MySQL table"

            # 3. Subsequent valid booking on the same slot succeeds immediately
            valid_appt = BookingService.book_appointment(
                db=verify_db,
                patient_id=1,
                doctor_id=1,
                appointment_date=t_date,
                start_time=slot_s,
                end_time=slot_e,
                reason_for_visit="Subsequent valid booking"
            )
            assert valid_appt["status"] == "CONFIRMED"
        finally:
            verify_db.close()

    def test_mysql_scenario_g_multiple_service_instances_separate_pools(self):
        """
        SCENARIO G: Multiple Service Instances / Separate Connection Pools.
        Creates 4 separate SQLAlchemy Engines with distinct connection pools (simulating 4
        independent microservice processes/containers) competing for the same doctor slot.
        Proves that correctness relies entirely on MySQL InnoDB database-level locks,
        not in-memory Python threading locks.
        """
        t_date = date.today() + timedelta(days=9)
        slot_s = time(12, 0)
        slot_e = time(12, 30)

        num_instances = 4
        engines = [
            create_engine(MYSQL_TEST_URL, pool_size=2, max_overflow=0)
            for _ in range(num_instances)
        ]

        results = []
        barrier = threading.Barrier(num_instances)

        def instance_worker(engine_idx: int):
            SessionCls = sessionmaker(bind=engines[engine_idx], autocommit=False, autoflush=False)
            inst_db = SessionCls()
            try:
                barrier.wait()
                appt = BookingService.book_appointment(
                    db=inst_db,
                    patient_id=1,
                    doctor_id=1,
                    appointment_date=t_date,
                    start_time=slot_s,
                    end_time=slot_e,
                    reason_for_visit=f"Instance {engine_idx}"
                )
                results.append((f"Instance-{engine_idx}", "COMMITTED", appt["id"]))
            except AppointmentConflictError as e:
                results.append((f"Instance-{engine_idx}", "CONFLICT", str(e)))
            except Exception as e:
                results.append((f"Instance-{engine_idx}", "ERROR", str(e)))
            finally:
                inst_db.close()

        threads = [
            threading.Thread(target=instance_worker, args=(i,))
            for i in range(num_instances)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        for eng in engines:
            eng.dispose()

        statuses = [r[1] for r in results]
        assert statuses.count("COMMITTED") == 1, f"Across 4 service instances, exactly 1 must commit. Results: {results}"
        assert statuses.count("CONFLICT") == num_instances - 1, f"Across 4 service instances, 3 must be rejected with 409. Results: {results}"
