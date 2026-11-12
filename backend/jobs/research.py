import hashlib
import hmac
from collections import Counter

from sqlalchemy import text

from app.config import settings
from app.db import session
from app.services import vector
from app.services.anonymize import age_band


def pseudonym(encounter_id: str) -> str:
    """Keyed hash of the encounter id. Without RESEARCH_SALT it cannot be linked back to the
    encounter, and it differs from the vector index id on purpose."""
    if len(settings.research_salt) < 16:
        raise RuntimeError("RESEARCH_SALT must be set (at least 16 characters)")
    return hmac.new(settings.research_salt.encode(), str(encounter_id).encode(), hashlib.sha256).hexdigest()[:32]


def quasi_identifiers(inp: vector.NoteInputs) -> tuple:
    primary = inp.diagnoses[0][0][:3] if inp.diagnoses else "none"
    return (age_band(inp.age) if inp.age is not None else None, inp.sex, inp.specialty, primary)


def eligible(candidates: dict[str, tuple], existing: Counter, k: int) -> tuple[set[str], int]:
    """k-anonymity guard. A case is exported only if at least k cases (already exported + waiting)
    share its quasi-identifiers. Others stay pending and are retried tomorrow, when the group may
    have grown. Returns (pseudonyms to export, number held back)."""
    sizes = Counter(existing)
    for qi in candidates.values():
        sizes[qi] += 1
    ok = {pid for pid, qi in candidates.items() if sizes[qi] >= k}
    return ok, len(candidates) - len(ok)


def run_export() -> dict:
    """Copy signed notes into research.cases with direct identifiers removed or replaced.
    This is a basic safeguard, not a guarantee: free text can still hold something identifying."""
    k = settings.research_k
    db = session.SessionLocal()
    try:
        done = {r[0] for r in db.execute(text("SELECT pid FROM research.cases"))}
        existing = Counter((r.age_band, r.sex, r.specialty, r.primary_cat) for r in db.execute(
            text("SELECT age_band, sex, specialty, primary_cat FROM research.cases")))
        cands, errors = {}, 0
        for (eid,) in db.execute(text("SELECT encounter_id FROM soap_notes WHERE verified_at IS NOT NULL "
                                      "ORDER BY verified_at")).all():
            pid = pseudonym(str(eid))
            if pid in done:
                continue
            try:
                cands[pid] = vector.collect_inputs(db, eid)
            except Exception:                    # e.g. a name that cannot be read: it cannot be redacted either
                errors += 1
        ok, held = eligible({pid: quasi_identifiers(i) for pid, i in cands.items()}, existing, k)
        for pid in ok:
            inp = cands[pid]
            doc, payload = vector.build_document(inp), vector.build_payload(inp, "")
            db.execute(text("""
                INSERT INTO research.cases (pid, year_month, age_band, sex, specialty, primary_cat,
                                            icd10_cats, drugs, text_anon)
                VALUES (:pid, :ym, :ab, :sex, :sp, :pc, CAST(:cats AS text[]), CAST(:drugs AS text[]), :t)
                ON CONFLICT (pid) DO NOTHING"""),
                {"pid": pid, "ym": inp.signed_at.strftime("%Y-%m"), "ab": payload["age_band"],
                 "sex": inp.sex, "sp": inp.specialty, "pc": quasi_identifiers(inp)[3],
                 "cats": payload["icd10_cat"], "drugs": payload["drugs"], "t": doc})
        db.commit()
        return {"k": k, "pending": len(cands), "exported": len(ok), "held_back_for_k": held,
                "skipped_unreadable": errors}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
