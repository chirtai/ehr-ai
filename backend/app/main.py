import logging
from contextlib import asynccontextmanager
from pathlib import Path

import redis
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from qdrant_client import QdrantClient
from sqlalchemy import text

from app.config import settings
from app.db.session import engine

from app.api import auth, chat, patient, doctor, search
from app.services import semantic_flag


FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
STATIC_APPS = ("portal", "chat", "shared")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.semantic_enabled:
        try:
            semantic_flag.warmup()
        except Exception:
            logging.getLogger(__name__).exception("semantic warmup failed")
    yield


app = FastAPI(title="Clinical EHR and AI Triage",  lifespan=lifespan)
app.include_router(auth.router)
app.include_router(patient.router)
app.include_router(chat.router)
app.include_router(doctor.router)
app.include_router(search.router)


@app.middleware("http")
async def frontend_security_headers(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith(tuple("/" + n for n in STATIC_APPS)):
        # Only our own scripts and styles may run: a second line of defence against XSS
        resp.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


for _name in STATIC_APPS:       # mounted only if the folder exists, so a missing one cannot crash startup
    _folder = FRONTEND / _name
    if _folder.is_dir():
        app.mount(f"/{_name}", StaticFiles(directory=_folder, html=True), name=_name)

        
@app.get("/health")
def health():
    status = {}

    # --- PostgreSQL ---
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        status["postgres"] = "ok"
    except Exception as e:
        status["postgres"] = f"error: {e}"

    # --- Redis ---
    try:
        r = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2)
        r.ping()
        status["redis"] = "ok"
    except Exception as e:
        status["redis"] = f"error: {e}"

    # --- Qdrant ---
    try:
        QdrantClient(url=settings.qdrant_url, timeout=3).get_collections()
        status["qdrant"] = "ok"
    except Exception as e:
        status["qdrant"] = f"error: {e}"

    return status