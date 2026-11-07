import random
import sys
from datetime import date, datetime, timedelta, timezone

from qdrant_client.models import PointIdsList

from app.crypto import encrypt_text
from app.db import models as m
from app.db.session import SessionLocal
from app.services import soap, vector
from scripts import reindex

# Synthetic, already-signed cases so the search has something to find. All data is invented.
MARK = "demo-search-"
FIRST = ["Anh", "Binh", "Chi", "Dung", "Hoa", "Khanh", "Lan", "Minh", "Nam", "Phuong", "Quang", "Thao"]
LAST = ["Nguyen", "Tran", "Pham", "Hoang", "Dang", "Bui"]

SCENARIOS = [
    dict(spec="ent", sym="ear pain", dur="3 days", sev=7, assoc=["fluid draining from ear"],
         dx=("H66.9", "Otitis media, unspecified"), drugs=["amoxicillin 500 mg"]),
    dict(spec="ent", sym="rash after amoxicillin", dur="2 days", sev=5, assoc=["itching"],
         dx=("H66.9", "Otitis media, unspecified"), drugs=["azithromycin 250 mg"],
         allergy=("Amoxicillin", "rash")),
    dict(spec="cardiology", sym="chest pain", dur="1 hour", sev=8, assoc=["sweating"],
         dx=("R07.4", "Chest pain, unspecified"), drugs=["aspirin 300 mg"]),
    dict(spec="respiratory", sym="cough", dur="2 weeks", sev=4, assoc=["wheezing"],
         dx=("J45.9", "Asthma, unspecified"), drugs=["salbutamol inhaler"]),
    dict(spec="gastroenterology", sym="upper abdominal pain", dur="5 days", sev=6, assoc=["nausea"],
         dx=("K29.7", "Gastritis, unspecified"), drugs=["omeprazole 20 mg"]),
    dict(spec="neurology", sym="headache", dur="3 days", sev=7, assoc=["light sensitivity"],
         dx=("G43.9", "Migraine, unspecified"), drugs=["Panadol 500mg"]),
    dict(spec="musculoskeletal", sym="low back pain", dur="2 weeks", sev=5, assoc=[],
         dx=("M54.5", "Low back pain"), drugs=["ibuprofen 400 mg"]),
    dict(spec="musculoskeletal", sym="stomach pain after ibuprofen", dur="3 days", sev=6, assoc=["nausea"],
         dx=("K29.7", "Gastritis, unspecified"), drugs=["paracetamol 500 mg"], allergy=("Ibuprofen", "stomach pain")),
    dict(spec="urology", sym="burning urination", dur="2 days", sev=5, assoc=["frequent urination"],
         dx=("N39.0", "Urinary tract infection, site not specified"), drugs=["ciprofloxacin 500 mg"]),
    dict(spec="general_medicine", sym="routine diabetes review", dur="6 months", sev=1, assoc=[],
         dx=("E11.9", "Type 2 diabetes mellitus without complications"), drugs=["metformin 500 mg"]),
]


def clean() -> None:
    db = SessionLocal()
    try:
        pids = [p.id for p in db.query(m.Patient).filter(m.Patient.phone_hash.like(MARK + "%"))]
        eids = [str(e.id) for e in db.query(m.Encounter).filter(m.Encounter.patient_id.in_(pids))]
        for e in db.query(m.Encounter).filter(m.Encounter.patient_id.in_(pids)):
            db.delete(e)                               # the database cascades to notes, orders, ...
        db.flush()
        db.query(m.Patient).filter(m.Patient.id.in_(pids)).delete(synchronize_session=False)
        db.commit()
        client = vector.get_client()
        if eids and client.collection_exists(vector.collection()):
            client.delete(vector.collection(), points_selector=PointIdsList(points=eids))
        print(f"removed {len(pids)} demo patients and {len(eids)} cases")
    finally:
        db.close()


def make(count: int) -> None:
    rng = random.Random(42)
    db = SessionLocal()
    try:
        doctor = db.query(m.User).filter_by(email="doctor@demo1.vn").one()
        now = datetime.now(timezone.utc)
        for i in range(count):
            sc = SCENARIOS[i % len(SCENARIOS)]
            sex, age = rng.choice("MF"), rng.randint(18, 85)
            first, last = rng.choice(FIRST), rng.choice(LAST)
            p = m.Patient(full_name_enc=encrypt_text(f"{last} Van {first}"), sex=sex,
                          dob=date.today() - timedelta(days=age * 365 + rng.randint(0, 300)),
                          phone_hash=MARK + f"{i}-{rng.getrandbits(32):08x}")
            db.add(p)
            db.flush()
            allergies = []
            if sc.get("allergy"):
                db.add(m.Allergy(patient_id=p.id, substance=sc["allergy"][0], reaction=sc["allergy"][1],
                                 severity="moderate"))
                allergies = [f"{sc['allergy'][0]} - {sc['allergy'][1]}"]
            chronic = ["Hypertension"] if age > 50 and rng.random() < 0.5 else []
            for c in chronic:
                db.add(m.MedicalHistory(patient_id=p.id, type="chronic", description=c, icd10="I10"))
            ctx = {"age": age, "sex": sex, "chronic": chronic, "surgeries": [], "family": [],
                   "allergies": allergies}
            data = {"chief_complaint": sc["sym"],
                    "symptoms": [{"name": sc["sym"], "duration": sc["dur"], "severity": sc["sev"]}],
                    "associated_symptoms": sc["assoc"], "pertinent_negatives": [], "current_medications": []}
            enc = m.Encounter(patient_id=p.id, status="done", screening_done=True, specialty=sc["spec"],
                              triage_score=25, triage_level="normal", triage_reasons=[],
                              assigned_doctor_id=doctor.id)
            db.add(enc)
            db.flush()
            draft = soap.build_template(data=data, ctx=ctx, enc=enc, first_message=f"my name is {first}, {sc['sym']}")
            final = {"S": draft["S"], "O": "Temp 37.0 C, BP 120/80. Examination findings recorded (synthetic).",
                     "A": f"{sc['dx'][1]} (synthetic case).",
                     "P": f"Prescribed {sc['drugs'][0]}. Advise {first} to return if symptoms worsen.",
                     "meta": {"source": "demo"}}
            db.add(m.ExtractedData(encounter_id=enc.id, data=data))
            db.add(m.SoapNote(encounter_id=enc.id, ai_draft=draft, final_version=final,
                              verified_by=doctor.id, verified_at=now))
            db.add(m.EncounterDiagnosis(encounter_id=enc.id, code=sc["dx"][0], display=sc["dx"][1],
                                        added_by=doctor.id))
            db.add(m.Prescription(encounter_id=enc.id, drug=sc["drugs"][0], prescribed_by=doctor.id,
                                  allergy_status="clear"))
            db.commit()
        print(f"created {count} signed synthetic cases")
    finally:
        db.close()


if __name__ == "__main__":
    if "--clean" in sys.argv:
        clean()
        sys.exit(0)
    n = int(sys.argv[sys.argv.index("--count") + 1]) if "--count" in sys.argv else 60
    make(n)
    sys.exit(1 if reindex.run() else 0)
