from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import models as m
from app.db.session import get_db
from app.deps import get_current_user
from app.security import create_access_token, verify_password
from app.services.audit import log_action

router = APIRouter(prefix="/auth", tags=["auth"])

# Dummy hashes are used to ensure that the time taken is the same regardless of whether the email exists or not
_DUMMY_HASH = "$2b$12$C6UzMDM.H6dfI/f/IKcEeO5G8Zk1fN1c0m2yq1o5Qq1vX3p6h5y9S"


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeOut(BaseModel):
    id: str
    email: str
    role: str
    display_name: str | None


@router.post("/login", response_model=TokenOut)
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    from app.services import ratelimit

    email = form.username.lower().strip()

    if ratelimit.is_locked(email):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many incorrect attempts. Please wait 15 minutes.")

    user = db.query(m.User).filter(m.User.email == email).first()
    hashed = user.password_hash if user else _DUMMY_HASH
    ok = verify_password(form.password, hashed)

    if not user or not ok or not user.is_active:
        ratelimit.record_fail(email)
        log_action(db, None, "login_failed", f"email:{email}", request)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")

    ratelimit.reset(email)
    log_action(db, user.id, "login", f"user:{user.id}", request)
    return TokenOut(access_token=create_access_token(str(user.id), user.role))


@router.get("/me", response_model=MeOut)
def me(user: m.User = Depends(get_current_user)):
    return MeOut(id=str(user.id), email=user.email, role=user.role,
                 display_name=user.display_name)