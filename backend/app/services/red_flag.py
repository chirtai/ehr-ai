import re
from dataclasses import dataclass

from app.config import settings
from app.services.text_norm import text_variants


# ---------- Thông báo ----------
def emergency_message() -> str:
    n = settings.emergency_number
    return (
        f"What you describe could be a medical emergency. "
        f"Please call {n} or go to the nearest emergency room right now. "
        f"Do not wait, and do not drive yourself if you feel unwell. "
        f"This chat has been paused for your safety."
    )


def crisis_message() -> str:
    n = settings.emergency_number
    return (
        f"I'm really sorry you're going through this, and I'm glad you told me. "
        f"Your safety matters. If you might act on these thoughts or are in immediate "
        f"danger, please call {n} now. You can also reach {settings.crisis_line_text}. "
        f"Please don't stay alone with this: tell someone near you right away. "
        f"This chat has been paused so that you can get that support."
    )


def soft_message(category: str) -> str:
    n = settings.emergency_number
    if category == "suicide_self_harm":
        return (
            f"It sounds like things may be very hard right now. If you are thinking "
            f"about harming yourself, please call {n} or reach {settings.crisis_line_text} "
            f"now. I will also let the care team know."
        )
    return (
        f"If what you are feeling is an emergency, please call {n} now instead of "
        f"waiting. I will let the care team know about this right away."
    )


@dataclass(frozen=True)
class Flag:
    category: str
    level: str       # "hard" | "soft"
    source: str      # screening | regex | semantic
    matched: str
    message: str


# ---------- Sample set (normalized), Order = priority ----------
RED_FLAG_PATTERNS: dict[str, list[str]] = {
    "suicide_self_harm": [
        r"\bkill(ing)? my ?self\b",
        r"\bsuicid(e|al)\b",
        r"\bwant(ed)? to die\b",
        r"\bend(ing)? my (own )?life\b",
        r"\btake my own life\b",
        r"\bbetter off dead\b",
        r"\bdo not want to (live|be alive|be here)\b",
        r"\bno reason to live\b",
        r"\bhurt(ing)? my ?self\b",
        r"\bcannot (take|do|go on|handle) (this|it|any ?more)\b[^|]{0,20}\b(anymore|any more|longer)\b",
        r"\bcannot take this (pain|life|anymore)\b",
        r"\bcan not go on\b",
        r"\bnot worth living\b",
    ],
    "overdose": [
        r"\boverdos\w*",
        r"\btook too many (pills|tablets|capsules)\b",
        r"\bswallowed (a lot of )?(pills|poison|bleach)\b",
        r"\b(whole|entire|full) (bottle|pack|box|strip) of\b",
        r"\b(handful|lot) of (pills|tablets|tylenol|paracetamol|acetaminophen|ibuprofen|aspirin)\b",
        r"\b(tylenol|paracetamol|acetaminophen)\b[^|]{0,30}\b(bottle|too much|alcohol)\b",
    ],
    "breathing": [
        r"\bshort(ness)? of breath\b",
        r"\bcannot (breathe|breath|catch my breath)\b",
        r"\bcannot get (any |enough )?(air|oxygen)\b",
        r"\bnot able to (breathe|breath|get (any |enough )?air)\b",
        r"\b(trouble|difficulty|hard|struggl\w*|unable|gasping)\b[^|]{0,15}\bbreath\w*",
        r"\bgasping for (air|breath)\b",
        r"\bchoking\b",
        r"\blips\b[^|]{0,15}\b(blue|purple)\b",
    ],
    "chest_pain": [
        r"\bchest\b[^|]{0,25}\b(pain|pains|pressure|tightness|tight|crushing|squeezing|heaviness)\b",
        r"\b(pain|pains|pressure|tightness|heaviness)\b[^|]{0,15}\b(in|on|across) (my |the )?chest\b",
        r"\bchest\b[^|]{0,15}\b(hurts?|burning|aching|stabbing)\b",
        r"\bchest\b[^|]{0,30}\b(elephant|vice|vise|brick)\b",
        r"\b(elephant|vice|vise|brick)\b[^|]{0,30}\bchest\b",
        r"\b(weight|rock|band)\b[^|]{0,10}\b(on|around|across) (my |the )?chest\b",
        r"\b(having|think i am having|think i have)\b[^|]{0,15}\bheart attack\b",
    ],
    "hematemesis": [
        r"\b(vomit\w*|throw\w* up|threw up|puk\w*)\b[^|]{0,25}\bblood\b",
        r"\bblood\b[^|]{0,20}\b(vomit\w*|throw\w* up)\b",
        r"\b(puking|vomiting|vomited|throwing up|threw up|puke)\b[^|]{0,20}\bred\b",
        r"\bcoffee ground",
        r"\bcough\w*[^|]{0,15}\bblood\b",
    ],
    "bleeding": [
        r"\b(black|tarry)\b[^|]{0,10}\b(stool|stools|poop)\b",
        r"\b(stool|stools|poop)\b[^|]{0,15}\b(black|tarry)\b",
        r"\bblood in (my )?(stool|stools|poop)\b",
        r"\bbleeding\b[^|]{0,20}\b(heavily|a lot|profusely|will not stop|not stopping)\b",
        r"\bcannot stop (the )?bleeding\b",
    ],
    "stroke": [
        r"\bface\b[^|]{0,15}\b(droop\w*|numb|dropping)\b",
        r"\b(mini ?stroke|tia)\b[^|]{0,40}\b(now|today|currently|still)\b",
        r"\barm\b[^|]{0,15}\b(numb|weak|heavy)\b[^|]{0,30}\b(now|today|suddenly)\b",
        r"\bslurred speech\b|\bslurring\b",
        r"\b(cannot|unable to) (speak|talk)\b",
        r"\bsudden\b[^|]{0,20}\b(weakness|numbness|confusion|vision loss|loss of vision|blindness)\b",
        r"\b(weak|numb)\w*[^|]{0,10}\bon one side\b",
        r"\b(one side|half) of (my )?(body|face)\b",
        r"\bworst headache\b",
        r"\bthunderclap\b",
    ],
    "metabolic": [
        r"\b(blood sugar|bs|glucose)\b[^|]{0,15}\b(3[0-9]{2}|[4-9][0-9]{2})\b",
        r"\b(blood sugar|bs|glucose)\b[^|]{0,15}\b(very high|extremely high|dangerously)\b",
        r"\b(extremely|very) thirsty\b[^|]{0,30}\b(urinat\w*|peeing|dizzy|confus\w*)\b",
        r"\bfruity (breath|smell)\b",
        r"\b(blood sugar|glucose)\b[^|]{0,15}\b(very low|too low|crashed)\b",
    ],
    "consciousness": [
        r"\bpass(ed|ing)? out\b",
        r"\bfaint(ed|ing)\b",
        r"\bblack(ed|ing)? out\b",
        r"\bunconscious\b|\bunresponsive\b",
        r"\bseizure\w*|\bconvuls\w*",
        r"\bnot wake( up)?\b",
    ],
    "anaphylaxis": [
        r"\banaphyla\w*",
        r"\bthroat\b[^|]{0,15}\bclos\w*",
        r"\b(tongue|lips)\b[^|]{0,15}\b(swelling|swollen)\b",
    ],
}

_COMPILED = {c: [re.compile(p) for p in ps] for c, ps in RED_FLAG_PATTERNS.items()}

_NEGATORS = {"no", "not", "without", "never", "denies", "deny", "free"}
_NEVER_NEGATE = {"suicide_self_harm", "overdose"}


def _is_negated(text: str, start: int) -> bool:
    clause_start = text.rfind("|", 0, start) + 1 
    last_words = text[clause_start:start].split()[-3:]
    return any(w in _NEGATORS for w in last_words)


# Strict layer, errors must propagate (fail closed)
def check_rules(text: str) -> Flag | None:
    variants = text_variants(text)
    for category, patterns in _COMPILED.items():
        for t in variants:
            for pat in patterns:
                for m in pat.finditer(t):
                    if category not in _NEVER_NEGATE and _is_negated(t, m.start()):
                        continue
                    msg = crisis_message() if category == "suicide_self_harm" \
                        else emergency_message()
                    return Flag(category, "hard", "regex", m.group(0), msg)
    return None # no pattern found by the rules

# True if any self-harm or overdose pattern matches without a negation in front of it.
# All matches count: "I am not suicidal but I took too many pills" is not a denial.
def has_plain_critical_match(text: str) -> bool:
    return any(not _is_negated(t, m.start())
               for category in _NEVER_NEGATE
               for t in text_variants(text)
               for pat in _COMPILED[category]
               for m in pat.finditer(t))


def all_matches(text: str) -> list[tuple[str, str]]:
    found = []
    for category, patterns in _COMPILED.items():
        for t in text_variants(text):
            for pat in patterns:
                for m in pat.finditer(t):
                    if category not in _NEVER_NEGATE and _is_negated(t, m.start()):
                        continue
                    found.append((category, m.group(0)))
    return sorted(set(found))