import redis

from app.config import settings

_r = redis.Redis.from_url(settings.redis_url, decode_responses=True)

MAX_FAILS = 5
WINDOW_SECONDS = 15 * 60


def _key(email: str) -> str:
    return f"login_fail:{email.lower().strip()}"


def is_locked(email: str) -> bool:
    return int(_r.get(_key(email)) or 0) >= MAX_FAILS


def record_fail(email: str) -> None:
    k = _key(email)
    n = _r.incr(k)
    if n == 1:
        _r.expire(k, WINDOW_SECONDS)


def reset(email: str) -> None:
    _r.delete(_key(email))