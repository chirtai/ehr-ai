from datetime import date
from passlib.context import CryptContext

from app.crypto import encrypt_text, hash_phone
from app.db import models as m
from app.db.session import SessionLocal

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def seed():
    db = SessionLocal()
    try:
        if db.query(m.User).filter_by(email="doctor@demo1.vn").first():
            print("Already seeded, skipping.")
            return

        doctor = m.User(
            email="doctor@demo1.vn", 
            password_hash=pwd.hash("Demo@12345"),
            role="doctor", 
            display_name="Dr. Demo1"
            )
        patient = m.Patient(
            full_name_enc=encrypt_text("Patient Demo1"),
            dob=date(1975, 5, 20), 
            sex="M",
            phone_hash=hash_phone("0900000001")
        )
        db.add_all([doctor, patient])
        db.flush() # Get patient.id without committing 

        db.add_all([
            m.User(
                email="patient@demo.vn",
                password_hash=pwd.hash("Demo@12345"),
                role="patient",
                display_name="Patient Demo1",
                patient_id=patient.id
            ),
            m.Allergy(
                patient_id=patient.id,
                substance="Penicillin",
                reaction="Hives",
                severity="moderate"
            ),
            m.MedicalHistory(
                patient_id=patient.id,
                type="chronic",
                description="Hypertension",
                icd10="I10",
                year=2018
            ),
            m.MedicalHistory(
                patient_id=patient.id,
                type="surgery",
                description="Appendectomy",
                year=2005
            ),
        ])
        db.commit() # Commit all changes
        print("Seeding complete: doctor@demo1.vn / patient@demo.vn (password Demo@12345)")
    finally:
        db.close()


if __name__ == "__main__":
    seed()