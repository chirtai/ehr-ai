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

# Declare Patient table & Constraints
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