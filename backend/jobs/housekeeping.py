from sqlalchemy import text

from app.config import settings
from app.db import session


def run() -> dict:
    """Close intakes nobody has touched for ABANDON_AFTER_HOURS. The data is kept (it is a medical
    record, we never delete it); the status only tells everyone the intake will not continue.
    An intake with a warning goes to the doctor queue instead, so that somebody looks at it.
    Redis needs no cleanup: every key we create (locks, rate limits, login failures) has a TTL."""
    with session.engine.begin() as c:
        rows = c.execute(text("""
            UPDATE encounters e SET status = CASE WHEN e.red_flag THEN 'waiting' ELSE 'abandoned' END,
                                    updated_at = now()
            WHERE e.status = 'intake'
              AND GREATEST(e.created_at,
                           COALESCE((SELECT max(m.created_at) FROM chat_messages m
                                     WHERE m.encounter_id = e.id), e.created_at))
                  < now() - make_interval(hours => :h)
            RETURNING e.id, e.status"""), {"h": settings.abandon_after_hours}).all()
        for r in rows:
            c.execute(text("INSERT INTO audit_log (user_id, action, resource) "
                           "VALUES (NULL, :a, :r)"),
                      {"a": "escalate_intake" if r.status == "waiting" else "abandon_intake",
                       "r": f"encounter:{r.id}"})
        stuck = c.execute(text("SELECT count(*) FROM encounters WHERE status = 'in_exam' "
                               "AND updated_at < now() - interval '12 hours'")).scalar()
        unindexed = c.execute(text("SELECT count(*) FROM soap_notes WHERE verified_at IS NOT NULL "
                                   "AND indexed_at IS NULL")).scalar()
    # reported, never changed automatically: releasing someone's case is a decision for people
    flagged = sum(r.status == "waiting" for r in rows)
    return {"abandoned": len(rows) - flagged, "flagged_sent_to_queue": flagged,
            "stuck_in_exam_over_12h": stuck, "signed_not_indexed": unindexed}
