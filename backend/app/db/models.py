import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime,
    ForeignKey, Index, Integer, LargeBinary, String,
    Text, Uuid, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base

# Create a Primary Key column in UUID v4 format.
def _uuid_pk():
    return mapped_column(Uuid(as_uuid=True), # return uuid.UUID
                         primary_key=True, 
                         default=uuid.uuid4()) # generate random UUID

# Create timestamp
def _now():
    return mapped_column(DateTime(timezone=True),
                         server_default=func.now()) # Assign timestamp using NOW() in PostgreSQL

# Declare Patient table
class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = (
        CheckConstraint("sex IN ('M', 'F', 'O')", name="ck_patients_sex"),
    )

    # Data fields (Columns)
    id: Mapped[uuid.UUID] = _uuid_pk()
    full_name_enc: Mapped[bytes] = mapped_column(LargeBinary)
    dob: Mapped[date] = mapped_column(Date)
    sex: Mapped[str] = mapped_column(String(1))
    phone_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = _now

# Declare Allergy table
class Allergy(Base):
    __tablename__ = "allergies"

    # Data fields (Columns)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    substance: Mapped[str] = mapped_column(String(200))
    reaction: Mapped[str | None] = mapped_column(String(300))
    severity: Mapped[str | None] = mapped_column(String(20))

# Declare Medical History table
class MedicalHistory(Base):
    __tablename__ = "medical_history"
    __table_args__ = (
        CheckConstraint("type IN ('chronic','surgery','family')", name="ck_history_type"),
    )

    # Data fields (Columns)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    icd10: Mapped[str | None] = mapped_column(String(10))
    year: Mapped[int | None] = mapped_column(Integer)

# Declare User table
class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('patient','doctor','admin')", name="ck_users_role"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    display_name: Mapped[str | None] = mapped_column(String(120))
    patient_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("patients.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _now()