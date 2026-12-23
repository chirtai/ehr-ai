import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, or_, text, update
from sqlalchemy.orm import Session

from app.config import settings
from app.crypto import decrypt_text
from app.db import models as m
from app.db.session import get_db
from app.deps import require_roles
from app.services import clinical, soap, terminology, triage, vector
from app.services.audit import log_action
from app.services.context import _age

log = logging.getLogger(__name__)
router = APIRouter(prefix="/doctor", tags=["doctor"])
doctor_only = require_roles("doctor")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _name(p: m.Patient) -> str:
    try:
        return decrypt_text(p.full_name_enc)
    except Exception:
        log.exception("could not decrypt a patient name")
        return "(unreadable)"


def _editable(db: Session, encounter_id: uuid.UUID, user: m.User) -> m.Encounter:
    """Lock the encounter row and check that this doctor may change it. The row lock
    serialises writers, so signing cannot race with adding a prescription."""
    enc = db.get(m.Encounter, encounter_id, with_for_update=True)
    if not enc:
        raise HTTPException(404, "Encounter not found")
    if enc.status == "done":
        raise HTTPException(409, "This case is already signed and closed")
    if enc.status != "in_exam":
        raise HTTPException(409, "Take this case first")
    if enc.assigned_doctor_id != user.id:
        raise HTTPException(403, "This case is assigned to another doctor")
    return enc


# ---------------- Queue ----------------
QUEUE_LIMIT = 300


def _queue_score(enc: m.Encounter) -> int | None:
    """An unfinished intake has no score yet. A self-harm warning must not wait for one."""
    if enc.triage_score is None and enc.red_flag_type == "suicide_self_harm":
        return triage.URGENT_AT
    return enc.triage_score


def _queue_order(now: datetime):
    """The same priority as _queue_score + clinical.queue_priority, in SQL: the cases must be
    ordered before QUEUE_LIMIT cuts the list, or an urgent one could be dropped."""
    unscored = case((m.Encounter.red_flag_type == "suicide_self_harm", triage.URGENT_AT), else_=50)
    priority = func.coalesce(m.Encounter.triage_score, unscored)
    if settings.queue_aging_per_10min > 0:
        waited = func.floor(func.extract("epoch", now - m.Encounter.created_at) / 600)
        priority += func.least(waited * settings.queue_aging_per_10min, settings.queue_aging_cap)
    return priority.desc(), m.Encounter.created_at


@router.get("/queue")
def queue(specialty: str | None = Query(default=None, max_length=40),
          user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    q = (db.query(m.Encounter, m.Patient, m.User.display_name)
         .join(m.Patient, m.Patient.id == m.Encounter.patient_id)
         .outerjoin(m.User, m.User.id == m.Encounter.assigned_doctor_id)
         # The patient was told that the care team knows about a warning, so a flagged intake is
         # listed before it is finished. It cannot be claimed until the patient stops chatting.
         .filter(or_(m.Encounter.status.in_(("waiting", "emergency", "in_exam")),
                     and_(m.Encounter.status == "intake", m.Encounter.red_flag.is_(True)))))
    if specialty:                # a case without a specialty yet must not disappear behind the filter
        q = q.filter(or_(m.Encounter.specialty == specialty, m.Encounter.specialty.is_(None)))
    now, items = _now(), []
    for enc, p, doctor_name in q.order_by(*_queue_order(now)).limit(QUEUE_LIMIT).all():
        wait = (now - enc.created_at).total_seconds() / 60
        reasons = [r for r in (enc.triage_reasons or []) if isinstance(r, dict) and r.get("points")]
        items.append({
            "id": str(enc.id), "status": enc.status,
            "triage_score": enc.triage_score, "triage_level": enc.triage_level,
            "priority": clinical.queue_priority(_queue_score(enc), wait,
                                                settings.queue_aging_per_10min,
                                                settings.queue_aging_cap),
            "specialty": enc.specialty, "red_flag_level": enc.red_flag_level,
            "red_flag_type": enc.red_flag_type, "wait_minutes": round(wait, 1),
            "created_at": enc.created_at, "assigned_to": doctor_name,
            "patient_name": _name(p), "age": _age(p.dob), "sex": p.sex,
            "why": [f"{r['factor']} +{r['points']}" for r in reasons],
        })
    return items       # not audited per call: the page polls; opening a record IS audited


# ---------------- One case ----------------
@router.get("/encounters/{encounter_id}")
def case_detail(encounter_id: uuid.UUID, request: Request,
                user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    enc = db.get(m.Encounter, encounter_id)
    if not enc:
        raise HTTPException(404, "Encounter not found")
    p = db.get(m.Patient, enc.patient_id)
    note = db.query(m.SoapNote).filter_by(encounter_id=enc.id).first()
    assigned = db.get(m.User, enc.assigned_doctor_id) if enc.assigned_doctor_id else None
    verifier = db.get(m.User, note.verified_by) if note and note.verified_by else None
    extracted = db.get(m.ExtractedData, enc.id)
    log_action(db, user.id, "view", f"encounter:{enc.id}", request)

    def rows(model):
        return db.query(model).filter_by(encounter_id=enc.id).order_by(model.id).all()

    return {
        "encounter": {
            "id": str(enc.id), "status": enc.status, "specialty": enc.specialty,
            "triage_score": enc.triage_score, "triage_level": enc.triage_level,
            "triage_reasons": enc.triage_reasons or [], "red_flag_level": enc.red_flag_level,
            "red_flag_type": enc.red_flag_type, "red_flag_source": enc.red_flag_source,
            "assigned_to": assigned.display_name if assigned else None,
            "created_at": enc.created_at},
        "patient": {
            "name": _name(p), "age": _age(p.dob), "sex": p.sex,
            "allergies": [{"substance": a.substance, "reaction": a.reaction,
                           "severity": a.severity}
                          for a in db.query(m.Allergy).filter_by(patient_id=p.id).all()],
            "history": [{"type": h.type, "description": h.description, "icd10": h.icd10,
                         "year": h.year}
                        for h in db.query(m.MedicalHistory).filter_by(patient_id=p.id)
                        .order_by(m.MedicalHistory.id).all()]},
        "transcript": [{"role": t.role, "content": t.content, "at": t.created_at}
                       for t in rows(m.ChatMessage)],
        # "asked" only steers the intake chat: it is not a finding
        "extracted": {k: v for k, v in (extracted.data if extracted else {}).items() if k != "asked"},
        "soap": {"draft": note.ai_draft if note else None,
                 "final": note.final_version if note else None,
                 "verified_at": note.verified_at if note else None,
                 "verified_by_name": verifier.display_name if verifier else None},
        "orders": [{"id": o.id, "type": o.type, "detail": o.detail} for o in rows(m.Order)],
        "prescriptions": [{"id": r.id, "drug": r.drug, "dose": r.dose, "frequency": r.frequency,
                           "duration": r.duration, "rxcui": r.rxcui,
                           "allergy_status": r.allergy_status,
                           "allergy_warnings": r.allergy_warnings or [],
                           "override_reason": r.override_reason}
                          for r in rows(m.Prescription)],
        "diagnoses": [{"id": x.id, "code": x.code, "display": x.display}
                      for x in rows(m.EncounterDiagnosis)],
        "can_edit": enc.status == "in_exam" and enc.assigned_doctor_id == user.id,
    }


@router.post("/encounters/{encounter_id}/claim")
def claim(encounter_id: uuid.UUID, request: Request,
          user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    # One conditional UPDATE: if two doctors click together, only one row matches
    res = db.execute(update(m.Encounter).where(
        m.Encounter.id == encounter_id,
        m.Encounter.status.in_(("waiting", "emergency")),
        m.Encounter.assigned_doctor_id.is_(None),
    ).values(status="in_exam", assigned_doctor_id=user.id))
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "This case is not available (already taken or closed)")
    db.commit()
    log_action(db, user.id, "claim", f"encounter:{encounter_id}", request)
    return {"claimed": True}


@router.post("/encounters/{encounter_id}/release")
def release(encounter_id: uuid.UUID, request: Request,
            user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    enc = _editable(db, encounter_id, user)
    enc.status = "emergency" if enc.red_flag_level == "hard" else "waiting"
    enc.assigned_doctor_id = None
    db.commit()
    log_action(db, user.id, "release", f"encounter:{encounter_id}", request)
    return {"released": True}


# ---------------- SOAP note ----------------
class SoapIn(BaseModel):
    S: str = Field(max_length=6000)
    O: str = Field(max_length=6000)
    A: str = Field(max_length=6000)
    P: str = Field(max_length=6000)


@router.put("/encounters/{encounter_id}/soap")
def save_soap(encounter_id: uuid.UUID, body: SoapIn, request: Request,
              user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    enc = _editable(db, encounter_id, user)
    note = db.query(m.SoapNote).filter_by(encounter_id=enc.id).with_for_update().first()
    if note is None:      # draft generation failed earlier: the doctor writes from scratch
        note = m.SoapNote(encounter_id=enc.id, ai_draft={
            "S": "", "O": soap.O_TEXT, "A": "", "P": "", "flags": [],
            "meta": {"source": "missing"}})
        db.add(note)
    final = {k: getattr(body, k) for k in clinical.SECTIONS}
    stats = clinical.edit_stats(note.ai_draft or {}, final)
    final["meta"] = {"edited_by": str(user.id), "edited_at": _now().isoformat(),
                     "edit_stats": stats}
    note.final_version = final        # a NEW dict; ai_draft is never touched
    db.commit()
    log_action(db, user.id, "edit", f"soap:{enc.id}", request)
    return {"saved": True, "edit_stats": stats}


# ---------------- Diagnoses (ICD-10) ----------------
class DiagnosisIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z][0-9]{2}(\.[0-9A-Za-z]{1,4})?$")


@router.get("/icd/search")
def icd_search(q: str = Query(min_length=3, max_length=80),
               user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    try:
        return [{"code": c.code, "display": c.display, "score": round(c.score, 2)}
                for c in terminology.search_icd(db, q, limit=10)]
    except Exception:
        log.exception("ICD search failed")
        db.rollback()
        raise HTTPException(503, "Diagnosis search is unavailable (is the ICD-10 data loaded?)")


@router.post("/encounters/{encounter_id}/diagnoses")
def add_diagnosis(encounter_id: uuid.UUID, body: DiagnosisIn, request: Request,
                  user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    code = body.code.upper()
    try:                          # never trust a code (or a name) sent by the client
        row = db.execute(text("SELECT display FROM terminology.concept "
                              "WHERE system='ICD10' AND code=:c AND tag='leaf'"),
                         {"c": code}).first()
    except Exception:
        log.exception("ICD lookup failed")
        db.rollback()
        raise HTTPException(503, "Diagnosis data unavailable (is ICD-10 loaded?)")
    if row is None:
        raise HTTPException(422, "Unknown or non-selectable ICD-10 code")
    enc = _editable(db, encounter_id, user)
    if db.query(m.EncounterDiagnosis).filter_by(encounter_id=enc.id, code=code).first():
        raise HTTPException(409, "This diagnosis is already on the case")
    db.add(m.EncounterDiagnosis(encounter_id=enc.id, code=code, display=row.display,
                                added_by=user.id))
    db.commit()
    log_action(db, user.id, "diagnose", f"encounter:{enc.id}:{code}", request)
    return {"added": code}


def _delete_child(db: Session, model, child_id: int, enc: m.Encounter) -> None:
    row = db.query(model).filter_by(id=child_id, encounter_id=enc.id).first()
    if not row:
        raise HTTPException(404, "Not found")
    db.delete(row)


@router.delete("/encounters/{encounter_id}/diagnoses/{item_id}")
def remove_diagnosis(encounter_id: uuid.UUID, item_id: int, request: Request,
                     user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    enc = _editable(db, encounter_id, user)
    _delete_child(db, m.EncounterDiagnosis, item_id, enc)
    db.commit()
    log_action(db, user.id, "diagnosis_delete", f"encounter:{enc.id}:{item_id}", request)
    return {"deleted": item_id}


# ---------------- Orders ----------------
class OrderIn(BaseModel):
    type: Literal["lab", "imaging", "other"]
    detail: str = Field(min_length=3, max_length=500)


@router.post("/encounters/{encounter_id}/orders")
def add_order(encounter_id: uuid.UUID, body: OrderIn, request: Request,
              user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    enc = _editable(db, encounter_id, user)
    row = m.Order(encounter_id=enc.id, type=body.type, detail=body.detail.strip(),
                  ordered_by=user.id)
    db.add(row)
    db.commit()
    log_action(db, user.id, "order", f"encounter:{enc.id}:{body.type}", request)
    return {"id": row.id}


@router.delete("/encounters/{encounter_id}/orders/{item_id}")
def remove_order(encounter_id: uuid.UUID, item_id: int, request: Request,
                 user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    enc = _editable(db, encounter_id, user)
    _delete_child(db, m.Order, item_id, enc)
    db.commit()
    log_action(db, user.id, "order_delete", f"encounter:{enc.id}:{item_id}", request)
    return {"deleted": item_id}


# ---------------- Prescriptions (with the allergy check) ----------------
class PrescriptionIn(BaseModel):
    drug: str = Field(min_length=2, max_length=200)
    rxcui: str | None = Field(default=None, pattern=r"^\d{1,12}$")
    dose: str | None = Field(default=None, max_length=100)
    frequency: str | None = Field(default=None, max_length=100)
    duration: str | None = Field(default=None, max_length=100)
    override_reason: str | None = Field(default=None, max_length=500)


@router.get("/drugs/search")
def drug_search(q: str = Query(min_length=3, max_length=80),
                user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    try:
        return terminology.search_drugs(db, q, limit=10)
    except Exception:
        log.exception("drug search failed")
        db.rollback()
        raise HTTPException(503, "Drug search is unavailable (is RxNorm loaded?)")


@router.post("/encounters/{encounter_id}/prescriptions")
def add_prescription(encounter_id: uuid.UUID, body: PrescriptionIn, request: Request,
                     user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    # Terminology lookups come BEFORE taking the row lock: if one fails we can roll back freely
    names: list[str] = []
    if body.rxcui:
        try:
            known = db.execute(text("SELECT 1 FROM terminology.concept "
                                    "WHERE system='RXNORM' AND code=:c"),
                               {"c": body.rxcui}).first()
            if known:
                names = [n for _, n in terminology.ingredients_of(db, body.rxcui)]
        except Exception:
            log.exception("RxNorm lookup failed")
            db.rollback()
            raise HTTPException(503, "Drug database unavailable: try again, or type the drug "
                                     "without picking a code")
        if not known:
            raise HTTPException(422, "Unknown RxCUI")

    enc = _editable(db, encounter_id, user)
    allergies = [a.substance for a in db.query(m.Allergy).filter_by(patient_id=enc.patient_id)]
    check = clinical.check_allergy(body.drug, names, allergies)
    override = (body.override_reason or "").strip()
    if check.status == "conflict" and len(override) < 10:
        raise HTTPException(409, detail={
            "code": "allergy_conflict", "warnings": check.warnings,
            "message": "Possible allergy conflict. Give a reason (at least 10 characters) "
                       "to prescribe anyway."})
    row = m.Prescription(
        encounter_id=enc.id, drug=body.drug.strip(), dose=body.dose, frequency=body.frequency,
        duration=body.duration, prescribed_by=user.id, rxcui=body.rxcui, ingredients=names or None,
        allergy_status=check.status, allergy_warnings=check.warnings or None,
        override_reason=override if check.status == "conflict" else None)
    db.add(row)
    db.commit()
    action = "allergy_override" if check.status == "conflict" else "prescribe"
    log_action(db, user.id, action, f"encounter:{enc.id}:rx:{row.id}:{check.status}", request)
    return {"id": row.id, "allergy": {"status": check.status, "warnings": check.warnings,
                                      "note": check.note}}


@router.delete("/encounters/{encounter_id}/prescriptions/{item_id}")
def remove_prescription(encounter_id: uuid.UUID, item_id: int, request: Request,
                        user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    enc = _editable(db, encounter_id, user)
    _delete_child(db, m.Prescription, item_id, enc)
    db.commit()
    log_action(db, user.id, "prescription_delete", f"encounter:{enc.id}:{item_id}", request)
    return {"deleted": item_id}


# ---------------- Sign ----------------
class SignIn(BaseModel):
    confirm: bool
    diagnosis_deferred: bool = False


@router.post("/encounters/{encounter_id}/sign")
def sign(encounter_id: uuid.UUID, body: SignIn, request: Request, background: BackgroundTasks,
         user: m.User = Depends(doctor_only), db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(422, detail={"problems": ["Please confirm that you reviewed the case"]})
    enc = _editable(db, encounter_id, user)
    note = db.query(m.SoapNote).filter_by(encounter_id=enc.id).with_for_update().first()
    n_dx = db.query(m.EncounterDiagnosis).filter_by(encounter_id=enc.id).count()
    problems = clinical.validate_sign(note.final_version if note else None, soap.O_TEXT,
                                      n_dx, body.diagnosis_deferred)
    if problems:
        raise HTTPException(422, detail={"problems": problems})

    final = dict(note.final_version)
    final["meta"] = {**final.get("meta", {}), "signed_by": str(user.id),
                     "signed_at": _now().isoformat(),
                     "diagnosis_deferred": body.diagnosis_deferred}
    note.final_version = final
    note.verified_by, note.verified_at = user.id, _now()
    enc.status = "done"
    db.commit()
    log_action(db, user.id, "sign", f"encounter:{enc.id}", request)
    if settings.vector_index_on_sign:     # after the response is sent; a failure never undoes the signature
        background.add_task(vector.index_in_background, str(enc.id))
    return {"signed": True}
