"""Read-only external models for Billing Service."""

from sqlalchemy import Column, Integer, String, DateTime
from app.db.session import Base


class ExternalUser(Base):
    """Logical mapping of users table owned by Identity Service."""
    __tablename__ = "users"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    role = Column(String(50), nullable=False)


class ExternalAppointment(Base):
    """Logical mapping of appointments table owned by Appointment Service."""
    __tablename__ = "appointments"
    __table_args__ = {"extend_existing": True}

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, nullable=False)
    doctor_id = Column(Integer, nullable=False)
    status = Column(String(50), nullable=False)
    appointment_date = Column(DateTime, nullable=True)

