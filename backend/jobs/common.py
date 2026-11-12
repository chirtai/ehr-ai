import json
import logging

from sqlalchemy import text

from app.db import session

log = logging.getLogger("jobs")


def schema_ready() -> bool:
    with session.engine.connect() as c:
        return c.execute(text("SELECT to_regclass('ops.job_runs') IS NOT NULL")).scalar()


def run_job(name: str, fn) -> bool:
    """Run one job and record it in ops.job_runs. A failing job is recorded, never raised, so the
    next job still runs. Returns True when the job succeeded."""
    with session.engine.begin() as c:
        run_id = c.execute(text("INSERT INTO ops.job_runs (job) VALUES (:j) RETURNING id"),
                           {"j": name}).scalar()
    log.info("job %s started (run %s)", name, run_id)
    try:
        summary, status = fn() or {}, "ok"
    except Exception as e:
        log.exception("job %s FAILED", name)
        first_line = (str(e).splitlines() or [""])[0][:200]      # never store a whole message: it may echo data
        summary, status = {"error": f"{type(e).__name__}: {first_line}"}, "failed"
    with session.engine.begin() as c:
        c.execute(text("UPDATE ops.job_runs SET finished_at = now(), status = :s, "
                       "summary = CAST(:d AS jsonb) WHERE id = :i"),
                  {"s": status, "d": json.dumps(summary, default=str), "i": run_id})
    log.info("job %s %s: %s", name, status, summary)
    return status == "ok"
