import sys

from app.db import models as m
from app.db.session import SessionLocal
from app.services import soap, triage
from app.services.context import load_patient_context

GREETING = ("Hi, I'm the clinic's automated intake assistant (not a doctor). "
            "What brings you in today?")
CASES = {
    "ear": dict(status="waiting", first="my ears are hurting badly",
                bot="Thank you. I have shared what you told me with the care team.",
                data={"chief_complaint": "ear pain",
                      "symptoms": [{"name": "ear pain", "duration": "3 days", "severity": 8}],
                      "associated_symptoms": ["fluid draining from ear"],
                      "pertinent_negatives": ["headache"],
                      "current_medications": ["panadol 1000mg"]}),
    "chest": dict(status="waiting", first="pressure in my chest since this morning",
                  bot="Thank you. I have shared what you told me with the care team.",
                  data={"chief_complaint": "chest pressure",
                        "symptoms": [{"name": "chest pain", "duration": "30 minutes",
                                      "severity": 8, "location": "center of chest"}],
                        "associated_symptoms": ["sweating"], "pertinent_negatives": [],
                        "current_medications": [], "medications_none": True}),
    "emergency": dict(status="emergency", first="I cannot breathe", flag="breathing",
                      bot="What you describe could be a medical emergency. This chat was paused.",
                      data={}),
    # Stored-XSS probe: the doctor's page must show this as plain text and run nothing
    "xss": dict(status="waiting",
                first='my head hurts <img src=x onerror="alert(1)"> <script>alert(2)</script>',
                bot="Thank you.",
                data={"chief_complaint": "headache <b>bold</b>",
                      "symptoms": [{"name": "headache", "severity": 3}],
                      "associated_symptoms": [], "pertinent_negatives": [],
                      "current_medications": []}),
}


def make(kind: str) -> None:
    spec = CASES[kind]
    db = SessionLocal()
    try:
        user = db.query(m.User).filter_by(email="patient@demo.vn").one()
        ctx = load_patient_context(db, user.patient_id)
        enc = m.Encounter(patient_id=user.patient_id, status=spec["status"], screening_done=True)
        if spec.get("flag"):
            enc.red_flag, enc.red_flag_level = True, "hard"
            enc.red_flag_type, enc.red_flag_source = spec["flag"], "regex"
        db.add(enc)
        db.flush()
        for role, content in (("assistant", GREETING), ("user", spec["first"]),
                              ("assistant", spec["bot"])):
            db.add(m.ChatMessage(encounter_id=enc.id, role=role, content=content))
        db.add(m.ExtractedData(encounter_id=enc.id, data=spec["data"]))
        result = (triage.emergency_result(spec["flag"], "regex") if spec.get("flag")
                  else triage.assess(spec["data"], age=ctx["age"], chronic=ctx["chronic"]))
        triage.apply(enc, result)
        soap.save_draft(db, enc, ctx, spec["data"], spec["first"])
        db.commit()
        print(f"{kind}: encounter {enc.id} score={enc.triage_score} {enc.triage_level} {enc.specialty}")
    finally:
        db.close()


if __name__ == "__main__":
    for k in (sys.argv[1:] or list(CASES)):
        make(k)
