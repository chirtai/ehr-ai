import json
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import text

from app.db import session

ACTIONS = ("llm_safety_error", "redflag_error", "interview_error", "allergy_override", "search",
           "login_failed", "abandon_intake", "escalate_intake", "sign", "red_flag", "red_flag_soft")


def window(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


def run(day: date | None = None) -> dict:
    """Daily numbers for the README and for noticing trouble. Defaults to yesterday (UTC)."""
    day = day or (datetime.now(timezone.utc).date() - timedelta(days=1))
    a, b = window(day)
    p = {"a": a, "b": b}
    with session.engine.begin() as c:
        one = lambda sql: c.execute(text(sql), p).scalar()                      # noqa: E731
        data = {
            "encounters_created": one("SELECT count(*) FROM encounters WHERE created_at >= :a AND created_at < :b"),
            "notes_signed": one("SELECT count(*) FROM soap_notes WHERE verified_at >= :a AND verified_at < :b"),
            "red_flags": {f"{r.level}/{r.source}": r.n for r in c.execute(text(
                "SELECT red_flag_level AS level, red_flag_source AS source, count(*) AS n FROM encounters "
                "WHERE created_at >= :a AND created_at < :b AND red_flag GROUP BY 1, 2"), p)},
            "audit": {r.action: r.n for r in c.execute(text(
                "SELECT action, count(*) AS n FROM audit_log WHERE at >= :a AND at < :b "
                "AND (action LIKE 'layer_error:%' OR action = ANY(:acts)) GROUP BY action"),
                {**p, "acts": list(ACTIONS)})},
        }
        s = c.execute(text(
            "SELECT avg((final_version->'meta'->'edit_stats'->>'overall')::float) AS sim, count(*) AS n "
            "FROM soap_notes WHERE verified_at >= :a AND verified_at < :b "
            "AND final_version->'meta'->'edit_stats'->>'overall' IS NOT NULL"), p).one()
        data["ai_draft_similarity_avg"] = round(s.sim, 3) if s.sim is not None else None
        data["notes_with_similarity"] = s.n
        c.execute(text("INSERT INTO ops.daily_metrics (day, data) VALUES (:d, CAST(:j AS jsonb)) "
                       "ON CONFLICT (day) DO UPDATE SET data = EXCLUDED.data, computed_at = now()"),
                  {"d": day, "j": json.dumps(data)})
    return {"day": day.isoformat(), **data}
