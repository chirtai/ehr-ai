import sys
import uuid

from app.db import models as m
from app.db.session import SessionLocal
from app.services import soap
from app.services.context import load_patient_context


def main(encounter_id: str, polish: bool) -> None:
    db = SessionLocal()
    try:
        enc = db.get(m.Encounter, uuid.UUID(encounter_id))
        row = db.get(m.ExtractedData, enc.id)
        ctx = load_patient_context(db, enc.patient_id)
        soap.save_draft(db, enc, ctx, row.data if row else {}, soap.first_user_message(db, enc.id))
        db.commit()
        print("template draft saved")
    finally:
        db.close()
    if polish:
        soap.polish_in_background(encounter_id)       # synchronous here, so you can see the log
        print("polish attempted (see log for the verdict)")


if __name__ == "__main__":
    main(sys.argv[1], "--polish" in sys.argv)