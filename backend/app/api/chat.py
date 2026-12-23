import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import models as m
from app.db.session import get_db
from app.deps import require_roles
from app.services import guard, interview, llm_safety, safety, screening, triage, soap
from app.services.audit import log_action
from app.services.context import load_patient_context
from app.services.red_flag import Flag, crisis_message, emergency_message

log = logging.getLogger(__name__)
router = APIRouter(prefix="/encounters", tags=["chat"])

GREETING = ("Hi, I'm the clinic's automated intake assistant (not a doctor). I'll ask a few "
            "questions so the doctor is prepared. What brings you in today?")


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class ScreeningIn(BaseModel):
    answers: dict[str, bool]


# ---------------- helpers ----------------
def _own_encounter(db: Session, encounter_id: uuid.UUID, user: m.User) -> m.Encounter:
    enc = db.get(m.Encounter, encounter_id)
    if not enc or enc.patient_id != user.patient_id:
        raise HTTPException(404, "Encounter not found")       # do not reveal existence
    return enc


def _locked_response(enc: m.Encounter) -> JSONResponse:
    message = crisis_message() if enc.red_flag_type == "suicide_self_harm" else emergency_message()
    return JSONResponse(status_code=423, content={"locked": True, "message": message})


def _unavailable_detail() -> str:
    return ("We could not safely process your message right now. "
            f"If this is an emergency, call {settings.emergency_number} now. "
            "Otherwise please try again in a moment.")


def _lock(db: Session, enc: m.Encounter, flag: Flag, user: m.User, request: Request):
    """Hard flag: lock the encounter on the server side and record why."""
    enc.red_flag = True
    enc.red_flag_type = flag.category
    enc.red_flag_level = "hard"
    enc.red_flag_source = flag.source
    enc.status = "emergency"
    triage.apply(enc, triage.emergency_result(flag.category, flag.source))   # top of the queue
    _draft_soap(db, enc) 
    db.add(m.ChatMessage(encounter_id=enc.id, role="assistant", content=flag.message))
    db.commit()
    log_action(db, user.id, "red_flag",
               f"encounter:{enc.id}:{flag.category}:{flag.source}", request)
    return {"locked": True, "category": flag.category, "message": flag.message}


def _chat_rows(db: Session, enc: m.Encounter) -> list[m.ChatMessage]:
    return db.query(m.ChatMessage).filter_by(encounter_id=enc.id).order_by(m.ChatMessage.id).all()


def _apply_soft(db: Session, enc: m.Encounter, flag: Flag, user: m.User,
                request: Request, resent: bool = False) -> str | None:
    """Record a soft flag for the doctor. Return the warning text only when it should be shown.

    To limit alarm fatigue the warning is shown once per encounter, except for
    self-harm and for a lifted rule lock, which are always shown again. A `resent` message
    also shows it again: the error that made the patient resend had replaced the warning.
    """
    first = enc.red_flag_level is None
    enc.red_flag = True
    # Triage and the queue rank self-harm higher, so it must not stay hidden behind an earlier
    # warning. Every warning is kept in the chat log below.
    if first or flag.category == "suicide_self_harm":
        enc.red_flag_level = "soft"
        enc.red_flag_type = flag.category
        enc.red_flag_source = flag.source
    db.add(m.ChatMessage(encounter_id=enc.id, role="system",
                         content=f"[soft flag: {flag.category}; {flag.source}; {flag.matched}]"))
    db.commit()
    log_action(db, user.id, "red_flag_soft",
               f"encounter:{enc.id}:{flag.category}:{flag.source}", request)
    # A soft flag from the rules is a lifted lock: the advice to call must not be swallowed
    if first or flag.category == "suicide_self_harm" or flag.source == "regex" or resent:
        return flag.message
    return None


def _score(enc: m.Encounter, data: dict, ctx: dict) -> None:
    """Compute and store the triage result. A scoring failure must never lose the patient
    or push them to the bottom of the queue, so it falls back to a mid-high priority."""
    try:
        result = triage.assess(
            data, age=ctx.get("age"), chronic=ctx.get("chronic") or [],
            flag_level=enc.red_flag_level, flag_category=enc.red_flag_type)
    except Exception:
        log.exception("triage scoring failed")
        result = triage.fallback_result("automatic scoring failed: review manually")
    triage.apply(enc, result)


def _draft_soap(db: Session, enc: m.Encounter, ctx: dict | None = None,
                data: dict | None = None) -> None:
    """Save the deterministic SOAP draft. Never raises: the intake must not fail because of it.
    A clinician can regenerate it with scripts/regen_soap.py."""
    try:
        ctx = ctx or load_patient_context(db, enc.patient_id)
        if data is None:
            row = db.get(m.ExtractedData, enc.id)
            data = row.data if row else {}
        soap.save_draft(db, enc, ctx, data, soap.first_user_message(db, enc.id))
    except Exception:
        log.exception("SOAP draft failed")


def _save_extracted(db: Session, encounter_id: uuid.UUID, data: dict) -> None:
    row = db.get(m.ExtractedData, encounter_id)
    if row is None:
        db.add(m.ExtractedData(encounter_id=encounter_id, data=data))
    else:
        row.data = data       # assign a NEW dict: in-place JSONB mutation is not detected


def _enter(user: m.User, enc: m.Encounter) -> None:
    """Rate limit + per-encounter lock. Raises HTTPException when the request must stop."""
    try:
        limited = guard.over_limit(str(user.id))
        got_lock = (not limited) and guard.acquire(str(enc.id))
    except Exception:
        log.exception("guard (redis) unavailable")
        raise HTTPException(503, detail=_unavailable_detail())
    if limited:
        raise HTTPException(429, "You are sending messages too fast. Please wait a moment.")
    if not got_lock:
        raise HTTPException(429, "Your previous message is still being processed.")


# ---------------- endpoints ----------------
@router.post("", status_code=201)
def create_encounter(request: Request,
                     user: m.User = Depends(require_roles("patient")),
                     db: Session = Depends(get_db)):
    if not user.patient_id:
        raise HTTPException(404, "No patient record linked to this account")
    enc = m.Encounter(patient_id=user.patient_id)
    db.add(enc)
    db.commit()
    db.refresh(enc)
    log_action(db, user.id, "create", f"encounter:{enc.id}", request)
    return {"encounter_id": str(enc.id), "status": enc.status}


@router.get("/screening")
def screening_questions(user: m.User = Depends(require_roles("patient"))):
    return {"questions": screening.QUESTIONS}


@router.post("/{encounter_id}/screening")
def submit_screening(encounter_id: uuid.UUID, body: ScreeningIn, request: Request,
                     user: m.User = Depends(require_roles("patient")),
                     db: Session = Depends(get_db)):
    enc = _own_encounter(db, encounter_id, user)
    if enc.status == "emergency":
        return _locked_response(enc)
    if enc.status != "intake" or enc.screening_done:
        raise HTTPException(409, "Screening already completed")
    try:
        flag = screening.evaluate(body.answers)
    except ValueError as e:
        raise HTTPException(422, str(e))

    db.add(m.ChatMessage(encounter_id=enc.id, role="system",
                         content="Safety screening answers: " + json.dumps(body.answers)))
    if flag:
        return _lock(db, enc, flag, user, request)

    enc.screening_done = True
    db.add(m.ChatMessage(encounter_id=enc.id, role="assistant", content=GREETING))
    db.commit()
    log_action(db, user.id, "screening", f"encounter:{enc.id}", request)
    return {"locked": False, "screening_done": True, "greeting": GREETING}


@router.post("/{encounter_id}/messages")
def send_message(encounter_id: uuid.UUID, body: MessageIn, request: Request,
                 background: BackgroundTasks,
                 user: m.User = Depends(require_roles("patient")),
                 db: Session = Depends(get_db)):
    enc = _own_encounter(db, encounter_id, user)
    _enter(user, enc)
    try:
        db.refresh(enc)
        return _process_message(db, enc, user, body.content, request, background)
    finally:
        guard.release(str(enc.id))


def _process_message(db: Session, enc: m.Encounter, user: m.User, content: str,
                     request: Request, background: BackgroundTasks):
    if enc.status == "emergency":
        return _locked_response(enc)
    if enc.status != "intake":
        raise HTTPException(409, "This intake has already been completed")
    if not enc.screening_done:
        raise HTTPException(409, "Please complete the safety questions first")

    # 1) Save the patient's message FIRST, even if a later step fails. After such a failure the
    # patient sends it again: it is not stored twice, but every safety check below runs again
    last = next((r for r in reversed(_chat_rows(db, enc)) if r.role != "system"), None)
    resent = last is not None and last.role == "user"
    if not (resent and last.content == content):
        db.add(m.ChatMessage(encounter_id=enc.id, role="user", content=content))
        db.commit()

    # 2) Layers A-C (normalize, regex, embedding). An error here = fail closed
    try:
        result = safety.assess(content)
    except Exception:
        log.exception("red flag detection failed")
        log_action(db, user.id, "redflag_error", f"encounter:{enc.id}", request)
        raise HTTPException(503, detail=_unavailable_detail())

    for layer in result.layer_errors:            # a soft layer failed: record it, never hide it
        log_action(db, user.id, f"layer_error:{layer}", f"encounter:{enc.id}", request)

    rule_hit = result.flag is not None and result.flag.level == "hard"
    if rule_hit and not settings.llm_rule_downgrade:
        return _lock(db, enc, result.flag, user, request)

    rows = _chat_rows(db, enc)
    last_assistant = next((r.content for r in reversed(rows) if r.role == "assistant"), None)

    # 3) Layer D: LLM safety classifier. An LLM that cannot answer = fail closed.
    # After a rule hit it can only lift the lock, so the patient is not kept waiting long
    judgement = None
    try:
        judgement = llm_safety.judge(content, last_assistant,
                                     timeout=settings.llm_rule_timeout if rule_hit else None)
    except Exception:
        log.exception("LLM safety classifier failed")
        db.add(m.ChatMessage(encounter_id=enc.id, role="system",
                             content="[LLM safety check unavailable for the previous message]"))
        db.commit()
        log_action(db, user.id, "llm_safety_error", f"encounter:{enc.id}", request)

    # Soft flag from the embedding layer: recorded unless the LLM clearly rejects it. The doctor
    # can still see a rejected match in the transcript
    warning = None
    if safety.dismissed(result.flag, judgement):
        db.add(m.ChatMessage(encounter_id=enc.id, role="system",
                             content=f"[possible match not confirmed by the LLM, no flag raised: "
                                     f"{result.flag.category}; {result.flag.matched}]"))
        db.commit()
        log_action(db, user.id, "red_flag_dismissed",
                   f"encounter:{enc.id}:{result.flag.category}:{result.flag.source}", request)
    elif result.flag and not rule_hit:
        warning = _apply_soft(db, enc, result.flag, user, request, resent)

    flag = safety.combine(content, result.flag, judgement)
    if flag and flag.level == "hard":
        return _lock(db, enc, flag, user, request)
    if judgement is None:
        raise HTTPException(503, detail=_unavailable_detail())

    if flag and flag is not result.flag:          # not yet recorded above
        warning = _apply_soft(db, enc, flag, user, request, resent) or warning
    if judgement.flag and judgement.flag is not flag:      # both layers warned: record both
        warning = _apply_soft(db, enc, judgement.flag, user, request, resent) or warning

    # 4) The interview: extract facts, then ask the next question (or finish)
    try:
        ctx = load_patient_context(db, enc.patient_id)
        row = db.get(m.ExtractedData, enc.id)
        turn = interview.run_turn(
            history=interview.build_messages(rows),
            data=row.data if row else {},
            last_question=last_assistant or "",
            user_text=content,
            user_turns=interview.count_user_turns(rows),
        )
    except Exception:
        log.exception("interview turn failed")
        log_action(db, user.id, "interview_error", f"encounter:{enc.id}", request)
        raise HTTPException(503, detail=_unavailable_detail())

    # 5) Persist the result; the intake ends when the turn says so
    _save_extracted(db, enc.id, turn.data)
    db.add(m.ChatMessage(encounter_id=enc.id, role="assistant", content=turn.reply))
    if turn.done:
        _score(enc, turn.data, ctx)                  # triage score + specialty + reasons
        _draft_soap(db, enc, ctx, turn.data)         # deterministic SOAP, always available
        enc.status = "waiting"
    db.commit()
    if turn.done:
        log_action(db, user.id, "interview_done", f"encounter:{enc.id}", request)
        if settings.soap_llm_polish:                 # runs after the response is sent
            background.add_task(soap.polish_in_background, str(enc.id))

    return {"locked": False, "message": turn.reply, "warning": warning, "done": turn.done}