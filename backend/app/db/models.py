import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime,
    ForeignKey, Index, Integer, LargeBinary, String,
    Text, Uuid, func, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


# Create a Primary Key column in UUID v4 format.
def _uuid_pk():
    return mapped_column(Uuid(as_uuid=True), # return uuid.UUID
                         primary_key=True, 
                         default=uuid.uuid4) # generate random UUID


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


# Declare Encounter table
class Encounter(Base):
    __tablename__ = "encounters"
    __table_args__ = (
        CheckConstraint(
            "status IN ('intake','emergency','waiting','in_exam','done','abandoned')",
            name="ck_encounters_status"),
        Index("ix_encounters_queue", "status", "triage_score"),
        CheckConstraint("red_flag_level IN ('hard','soft')", name="ck_encounters_flag_level"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"), index=True)
    assigned_doctor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="intake")
    triage_score: Mapped[int | None] = mapped_column(Integer)
    triage_level: Mapped[str | None] = mapped_column(String(20))
    triage_reasons: Mapped[list | None] = mapped_column(JSONB)
    specialty: Mapped[str | None] = mapped_column(String(50))
    red_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    red_flag_type: Mapped[str | None] = mapped_column(String(30))
    red_flag_level: Mapped[str | None] = mapped_column(String(10))    # hard | soft
    red_flag_source: Mapped[str | None] = mapped_column(String(20))   # screening|regex|semantic
    screening_done: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# Declare Chat Message table
class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user','assistant','system')", name="ck_chat_role"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("encounters.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


# Declare Extrated Data table 
class ExtractedData(Base):
    __tablename__ = "extracted_data"

    encounter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("encounters.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# Declare Soap Note table
class SoapNote(Base):
    __tablename__ = "soap_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("encounters.id", ondelete="CASCADE"), unique=True)
    ai_draft: Mapped[dict] = mapped_column(JSONB)
    final_version: Mapped[dict | None] = mapped_column(JSONB)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Declare Order table 
class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("encounters.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(30))      # lab | imaging | other
    detail: Mapped[str] = mapped_column(Text)
    ordered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _now()


# Declare Prescription table
class Prescription(Base):
    __tablename__ = "prescriptions"
    __table_args__ = (CheckConstraint(
        "allergy_status IN ('clear','conflict','not_checked')", name="ck_rx_allergy_status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("encounters.id", ondelete="CASCADE"), index=True)
    drug: Mapped[str] = mapped_column(String(200))
    dose: Mapped[str | None] = mapped_column(String(100))
    frequency: Mapped[str | None] = mapped_column(String(100))
    duration: Mapped[str | None] = mapped_column(String(100))
    prescribed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _now()
    rxcui: Mapped[str | None] = mapped_column(String(20))
    ingredients: Mapped[list | None] = mapped_column(JSONB)
    allergy_status: Mapped[str] = mapped_column(
        String(15), default="not_checked", server_default="not_checked")
    allergy_warnings: Mapped[list | None] = mapped_column(JSONB)
    override_reason: Mapped[str | None] = mapped_column(Text)


# Declare Audit Log table 
class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), index=True)
    action: Mapped[str] = mapped_column(String(50))     # view | edit | sign | login
    resource: Mapped[str] = mapped_column(String(200))  # vd: encounter:<id>
    ip: Mapped[str | None] = mapped_column(String(45))
    at: Mapped[datetime] = _now()


class EncounterDiagnosis(Base):
    __tablename__ = "encounter_diagnoses"
    __table_args__ = (UniqueConstraint("encounter_id", "code", name="uq_diag_encounter_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("encounters.id", ondelete="CASCADE"), index=True)
    system: Mapped[str] = mapped_column(String(10), default="ICD10")
    code: Mapped[str] = mapped_column(String(12))
    display: Mapped[str] = mapped_column(Text)          # copied from the terminology table
    added_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _now()