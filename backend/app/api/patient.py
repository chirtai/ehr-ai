import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.crypto import decrypt_text
from app.db import models as m
from app.db.session import get_db
from app.deps import get_current_user, require_roles
from app.services.audit import log_action

router = APIRouter(tags=["patient"])


@router.get("/patient/me")
def my_profile(
    request: Request,
    user: m.User = Depends(require_roles("patient")),
    db: Session = Depends(get_db),
):
    # Patients view their own records. No ID accepted from the client
    if not user.patient_id:
        raise HTTPException(404, "Account not linked to a patient profile")
    p = db.get(m.Patient, user.patient_id)
    log_action(db, user.id, "view", f"patient:{p.id}", request)
    return {"id": str(p.id), "full_name": decrypt_text(p.full_name_enc),
            "dob": p.dob, "sex": p.sex}


@router.get("/doctor/patients/{patient_id}")
def doctor_view_patient(
    patient_id: uuid.UUID,
    request: Request,
    user: m.User = Depends(require_roles("doctor")),
    db: Session = Depends(get_db),
):
    p = db.get(m.Patient, patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    log_action(db, user.id, "view", f"patient:{p.id}", request)
    return {"id": str(p.id), "full_name": decrypt_text(p.full_name_enc),
            "dob": p.dob, "sex": p.sex}