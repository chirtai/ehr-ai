import logging
from dataclasses import dataclass, field, replace

from app.config import settings
from app.services import semantic_flag
from app.services.llm_safety import Judgement
from app.services.red_flag import Flag, check_rules, has_plain_critical_match, soft_message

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


# A "no" that still quotes a warning sign contradicts itself and must not lift a lock.
# Self-harm and overdose also need the sentence itself to deny them, not only the model's "no".
def _may_lift_lock(message: str, judgement: Judgement | None) -> bool:
    return (settings.llm_rule_downgrade
            and judgement is not None and judgement.verdict == "no" and not judgement.evidence
            and not has_plain_critical_match(message))


def dismissed(first: Flag | None, judgement: Judgement | None) -> bool:
    """True when a clear "no" of the LLM removes a warning of the embedding layer.

    Embeddings match the topic, not the danger ("cough" resembles "coughing up blood").
    Self-harm and overdose warnings always stay, and so does a "no" that quotes a warning sign.
    """
    return (settings.llm_semantic_dismiss
            and first is not None and first.source == "semantic" and first.level == "soft"
            and first.category not in semantic_flag.ALWAYS_CHECK
            and judgement is not None and judgement.verdict == "no" and not judgement.evidence)


def combine(message: str, first: Flag | None, judgement: Judgement | None) -> Flag | None:
    """Merge the flag of layers A-C (`first`) with layer D. Pure function: the whole policy.

    `judgement` is None when the LLM could not run. The caller must then fail closed unless
    the returned flag is hard.
    """
    if first and first.level == "hard":
        if _may_lift_lock(message, judgement):
            return replace(first, level="soft", message=soft_message(first.category),
                           matched=f"{first.matched} (lock lifted: LLM saw no emergency)")
        return first
    if judgement is None:
        return first
    if dismissed(first, judgement):
        return None
    llm_flag = judgement.flag
    if llm_flag and llm_flag.level == "hard":
        return llm_flag
    return first or llm_flag
