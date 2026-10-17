from fastapi import Request
from sqlalchemy.orm import Session

from app.db import models as m


def log_action(db: Session, user_id, action: str, resource: str,
               request: Request | None = None) -> None:
    ip = request.client.host if request and request.client else None
    db.add(m.AuditLog(user_id=user_id, action=action, resource=resource[:200], ip=ip))
    db.commit()