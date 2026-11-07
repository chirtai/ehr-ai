import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.db import models as m
from app.db.session import get_db
from app.deps import require_roles
from app.services import vector
from app.services.audit import log_action

log = logging.getLogger(__name__)
router = APIRouter(prefix="/doctor", tags=["search"])


@router.get("/search")
def search_cases(request: Request, q: str = Query(min_length=3, max_length=300),
                 limit: int = Query(default=10, ge=1, le=25),
                 user: m.User = Depends(require_roles("doctor")), db: Session = Depends(get_db)):
    f = vector.parse_query(q, use_llm=settings.search_llm_parse)
    applied = vector.describe(f)
    try:
        hits = vector.search(f, limit=limit)
    except Exception:
        log.exception("search failed")
        raise HTTPException(503, "Search is unavailable (is Qdrant running and the index built?)")
    # the audit log keeps the interpreted filters, never the free text of the question
    log_action(db, user.id, "search", "filters:" + json.dumps(applied)[:180], request)
    return {"filters": applied, "results": hits}
