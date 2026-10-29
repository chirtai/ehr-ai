import logging

import redis

from app.config import settings

log = logging.getLogger(__name__)
_r = redis.Redis.from_url(settings.redis_url, decode_responses=True)

# A turn makes up to 3 model calls (layer D, extraction, question), each bounded by llm_timeout
LOCK_TTL = int(settings.llm_timeout * 3) + 30
MSG_LIMIT = 20          # messages per user per window
WINDOW = 60             # seconds


def acquire(encounter_id: str) -> bool:
    """Try to take the per-encounter lock. SET NX EX is atomic."""
    return bool(_r.set(f"enc_lock:{encounter_id}", "1", nx=True, ex=LOCK_TTL))


def release(encounter_id: str) -> None:
    try:
        _r.delete(f"enc_lock:{encounter_id}")
    except Exception:
        log.exception("could not release lock (it will expire on its own)")


def over_limit(user_id: str) -> bool:
    key = f"msg_rate:{user_id}"
    pipe = _r.pipeline()
    pipe.incr(key)
    pipe.expire(key, WINDOW, nx=True)      # set the TTL only on the first hit of the window
    count, _ = pipe.execute()
    return count > MSG_LIMIT