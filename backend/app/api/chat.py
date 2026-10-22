import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import models as m
from app.db.session import get_db
from app.deps import require_roles
from app.services import safety, screening
from app.services.audit import log_action
from app.services.red_flag import Flag, emergency_message

log = logging.getLogger(__name__)
router = APIRouter(prefix="/encounters", tags=["chat"])


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class ScreeningIn(BaseModel):
    answers: dict[str, bool]


def _own_encounter(db: Session, encounter_id: uuid.UUID, user: m.User) -> m.Encounter:
    enc = db.get(m.Encounter, encounter_id)
    if not enc or enc.patient_id != user.patient_id:
        raise HTTPException(404, "Encounter not found")      # not revealing its existence
    return enc


def _locked_response() -> JSONResponse:
    return JSONResponse(status_code=423, content={
        "locked": True, "message": emergency_message()})


def _lock(db: Session, enc: m.Encounter, flag: Flag, user: m.User, request: Request):
    enc.red_flag = True
    enc.red_flag_type = flag.category
    enc.red_flag_level = "hard"
    enc.red_flag_source = flag.source
    enc.status = "emergency"
    db.add(m.ChatMessage(encounter_id=enc.id, role="assistant", content=flag.message))
    db.commit()
    log_action(db, user.id, "red_flag",
               f"encounter:{enc.id}:{flag.category}:{flag.source}", request)
    return {"locked": True, "category": flag.category, "message": flag.message}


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
        return _locked_response()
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
    db.commit()
    log_action(db, user.id, "screening", f"encounter:{enc.id}", request)
    return {"locked": False, "screening_done": True}


@router.post("/{encounter_id}/messages")
def send_message(encounter_id: uuid.UUID, body: MessageIn, request: Request,
                 user: m.User = Depends(require_roles("patient")),
                 db: Session = Depends(get_db)):
    enc = _own_encounter(db, encounter_id, user)

    if enc.status == "emergency":
        return _locked_response()
    if enc.status != "intake":
        raise HTTPException(409, "This intake has already been completed")
    if not enc.screening_done:
        raise HTTPException(409, "Please complete the safety questions first")

    # 1) Save the message FIRST, even if the next step fails.
    db.add(m.ChatMessage(encounter_id=enc.id, role="user", content=body.content))
    db.commit()

    # 2) Red flag detected. Error = fail closed: Do NOT continue running
    try:
        result = safety.assess(body.content)
    except Exception:
        log.exception("red flag detection failed")
        log_action(db, user.id, "redflag_error", f"encounter:{enc.id}", request)
        raise HTTPException(503, detail=(
            "We could not safely process your message. "
            f"If this is an emergency, call {settings.emergency_number} now."))

    for layer in result.layer_errors:          # Soft layer failure: record
        log_action(db, user.id, f"layer_error:{layer}", f"encounter:{enc.id}", request)

    flag = result.flag
    if flag and flag.level == "hard":
        return _lock(db, enc, flag, user, request)

    warning = None
    if flag and flag.level == "soft":
        enc.red_flag = True                    # The doctor will find this case outstanding.
        if enc.red_flag_level is None:
            enc.red_flag_level = "soft"
            enc.red_flag_type = flag.category
            enc.red_flag_source = flag.source
        db.add(m.ChatMessage(encounter_id=enc.id, role="system",
                             content=f"[soft flag: {flag.category}; {flag.matched}]"))
        db.commit()
        log_action(db, user.id, "red_flag_soft",
                   f"encounter:{enc.id}:{flag.category}", request)
        warning = flag.message

    # 3) No AI yet: false answer. Will replace this section with LLM later.
    reply = "Thanks. (AI interview will be connected.)"
    db.add(m.ChatMessage(encounter_id=enc.id, role="assistant", content=reply))
    db.commit()
    return {"locked": False, "message": reply, "warning": warning}