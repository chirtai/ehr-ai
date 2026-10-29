import sys
import uuid

from app.db import models as m
from app.db.session import SessionLocal
from app.services import triage
from app.services.context import load_patient_context


def main(encounter_id: str, save: bool) -> None:
    db = SessionLocal()
    try:
        enc = db.get(m.Encounter, uuid.UUID(encounter_id))
        row = db.get(m.ExtractedData, enc.id)
        ctx = load_patient_context(db, enc.patient_id)
        res = triage.assess(row.data if row else {}, age=ctx["age"], chronic=ctx["chronic"],
                            flag_level=enc.red_flag_level, flag_category=enc.red_flag_type)
        print(res.score, res.level, res.specialty)
        for r in res.reasons:
            print(f"  {r['points']:+4d}  {r['factor']}: {r['detail']}")
        if save:
            triage.apply(enc, res)
            db.commit()
            print("saved")
    finally:
        db.close()


if __name__ == "__main__":
    main(sys.argv[1], "--save" in sys.argv)