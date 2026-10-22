import logging
from contextlib import asynccontextmanager

import redis
from fastapi import FastAPI
from sqlalchemy import text
from qdrant_client import QdrantClient

from app.config import settings
from app.db.session import engine

from app.api import auth, chat, patient
from app.services import semantic_flag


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