import logging
from dataclasses import dataclass, field

from app.config import settings
from app.services import semantic_flag
from app.services.red_flag import Flag, check_rules, soft_message

log = logging.getLogger(__name__)


@dataclass
class Assessment:
    flag: Flag | None = None
    layer_errors: list[str] = field(default_factory=list)


def assess(text: str) -> Assessment:
    # Class A+B (normalization, spell checking, regex): errors will appear -> fail closed
    flag = check_rules(text)
    if flag:
        return Assessment(flag=flag)

    # Class C (embedding): Errors are logged, NOT considered "safe" to silently ignore.
    result = Assessment()
    if settings.semantic_enabled:
        try:
            hit = semantic_flag.soft_hit(text)
            if hit:
                cat, example, score = hit
                result.flag = Flag(cat, "soft", "semantic",
                                   f"{example} (score={score:.2f})", soft_message(cat))
        except Exception:
            log.exception("semantic layer failed")
            result.layer_errors.append("semantic")
    return result