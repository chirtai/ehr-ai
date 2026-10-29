import re
from dataclasses import dataclass

from app.services.text_norm import normalize

RULES_VERSION = "rules-v1"
URGENT_AT = 60
SEMI_URGENT_AT = 35
LEVEL_ORDER = {"normal": 0, "semi_urgent": 1, "urgent": 2}


def level_for(score: int) -> str:
    if score >= URGENT_AT:
        return "urgent"
    if score >= SEMI_URGENT_AT:
        return "semi_urgent"
    return "normal"


@dataclass
class TriageResult:
    score: int
    level: str
    specialty: str
    reasons: list[dict]      # [{"factor": str, "points": int, "detail": str}], JSON-serializable


# ---------------- Severity ----------------
SEVERITY_POINTS = ((9, 30), (7, 20), (4, 10))     # (minimum severity, points); below 4 -> 0
UNKNOWN_SEVERITY_POINTS = 10                       # "not reported" must never look like "mild"


def _severity_points(sev: int) -> int:
    for low, pts in SEVERITY_POINTS:
        if sev >= low:
            return pts
    return 0


# ---------------- Risk symptom groups: name -> (weight, patterns) ----------------
# Patterns run on normalized text (lowercase, no accents, clause boundaries as "|").
def _c(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p) for p in patterns]


RISK: dict[str, tuple[int, list[re.Pattern]]] = {
    "chest_symptoms": (20, _c(
        r"\bchest\b[^|]{0,25}\b(pain|pains|pressure|tight\w*|discomfort|hurts?|squeez\w*)\b",
        r"\b(pain|pressure|tightness|discomfort)\b[^|]{0,20}\bchest\b")),
    "breathing": (25, _c(
        r"\bshort(ness)? of breath\b",
        r"\bbreathless\w*",
        r"\b(trouble|difficulty|hard|struggl\w*|unable)\b[^|]{0,15}\bbreath\w*",
        r"\bwheez\w*")),
    "neurological": (20, _c(
        r"\bconfus\w*", r"\bnumb\w*", r"\bslurr\w*", r"\bseizure\w*",
        r"\b(vision|sight)\b[^|]{0,15}\b(loss|lost|blurr\w*|double)\b",
        r"\bdouble vision\b",
        r"\bweakness\b[^|]{0,15}\b(arm|leg|face|side)\b",
        r"\bsevere headache\b")),
    "bleeding": (20, _c(
        r"\bbleed\w*", r"\bblood in\b", r"\bbloody\b", r"\bblack (stool|stools)\b")),
    "syncope": (15, _c(r"\bfaint\w*", r"\bpass\w* out\b", r"\bblack\w* out\b")),
    "allergy": (15, _c(
        r"\b(swell\w*|swollen)\b[^|]{0,15}\b(face|lips?|tongue|throat)\b",
        r"\b(face|lips?|tongue|throat)\b[^|]{0,15}\b(swell\w*|swollen)\b",
        r"\bhives\b")),
    "palpitations": (12, _c(
        r"\bpalpitation\w*", r"\bheart (racing|pounding|fluttering)\b")),
    "fever": (10, _c(r"\bfever\w*", r"\bhigh temperature\b", r"\bchills\b")),
    "dizziness": (8, _c(r"\bdizz\w*", r"\blightheaded\w*", r"\bvertigo\b")),
    "gi_loss": (8, _c(r"\bvomit\w*", r"\bdiarrh\w*")),
    "abdominal": (8, _c(
        r"\b(abdominal|stomach|belly)\b[^|]{0,15}\b(pain|ache|cramp\w*)\b")),
}
RISK_CAP = 35
HIGH_RISK_WEIGHT = 20          # groups at or above this weight put a floor under the score

# History that makes a symptom group more worrying (e.g. chest pain + hypertension)
_CARDIO_RESP = re.compile(
    r"\b(hypertension|high blood pressure|heart|cardiac|coronary|angina|diabet\w*|"
    r"asthma|copd|emphysema|bronchitis)\b")
_NEURO = re.compile(
    r"\b(hypertension|high blood pressure|diabet\w*|stroke|atrial|fibrillation|cholesterol)\b")
RELEVANT_HISTORY = {
    "chest_symptoms": _CARDIO_RESP, "breathing": _CARDIO_RESP,
    "palpitations": _CARDIO_RESP, "syncope": _CARDIO_RESP, "neurological": _NEURO,
}

ACUTE = re.compile(
    r"\b(sudden\w*|abrupt\w*|out of nowhere|just now|right now|minutes?|"
    r"(\d+|an?|few|couple of|several) hours?)\b")
WORSENING = re.compile(r"\b(worse|worsening|getting worse|spreading|increasing)\b")


# ---------------- Specialty routing ----------------
# Order = tie-break priority (earlier wins). Anything unmatched -> general_medicine.
SPECIALTY_ORDER = ["cardiology", "respiratory", "neurology", "gastroenterology", "ent",
                   "musculoskeletal", "urology", "dermatology", "mental_health"]
SPECIALTY_PATTERNS: dict[str, list[re.Pattern]] = {
    "cardiology": _c(r"\bchest\b", r"\bpalpitation\w*", r"\bheart\b",
                     r"\b(ankle|leg)s? swelling\b|\bswollen (ankles?|legs?)\b"),
    "respiratory": _c(r"\bcough\w*", r"\bbreath\w*", r"\bwheez\w*", r"\bphlegm\b|\bsputum\b"),
    "neurology": _c(r"\bheadache\w*", r"\bmigraine\w*", r"\bdizz\w*", r"\blightheaded\w*",
                    r"\bnumb\w*", r"\btingl\w*", r"\bseizure\w*", r"\bconfus\w*",
                    r"\bmemory\b", r"\btremor\w*"),
    "gastroenterology": _c(r"\b(abdominal|stomach|belly|tummy)\b", r"\bnausea\w*",
                           r"\bvomit\w*", r"\bdiarrh\w*", r"\bconstipat\w*",
                           r"\bheartburn\b", r"\bbloat\w*", r"\breflux\b"),
    "ent": _c(r"\bsore throat\b", r"\b(ear|ears|earache)\b", r"\bhearing\b",
              r"\brunny nose\b", r"\bblocked nose\b", r"\bsinus\w*", r"\bcongestion\b",
              r"\btonsil\w*", r"\bhoarse\w*"),
    "musculoskeletal": _c(r"\b(back|neck|knee|shoulder|hip|ankle|wrist|elbow|joint|muscle)s?\b"),
    "urology": _c(r"\burin\w*", r"\bpee\b", r"\bbladder\b", r"\bkidney\w*"),
    "dermatology": _c(r"\brash\w*", r"\bitch\w*", r"\bskin\b", r"\bhives\b", r"\bacne\b",
                      r"\bmole\b", r"\bblister\w*"),
    "mental_health": _c(r"\banxi\w*", r"\bdepress\w*", r"\bpanic\w*", r"\binsomnia\b",
                        r"\bcannot sleep\b", r"\bstress\w*", r"\bmood\b", r"\bhopeless\w*"),
}
# Used only when no keyword matched but a safety flag already points somewhere
FLAG_SPECIALTY = {
    "chest_pain": "cardiology", "breathing": "respiratory", "stroke": "neurology",
    "consciousness": "neurology", "hematemesis": "gastroenterology",
    "bleeding": "gastroenterology", "suicide_self_harm": "mental_health",
}


def route_specialty(primary: str, secondary: str, flag_category: str | None = None):
    """Return (specialty, detail). Primary text (complaint, symptoms) counts double."""
    best, best_score = "general_medicine", 0
    for spec in SPECIALTY_ORDER:
        pats = SPECIALTY_PATTERNS[spec]
        score = (sum(2 for p in pats if p.search(primary))
                 + sum(1 for p in pats if p.search(secondary)))
        if score > best_score:                    # strict ">": ties go to the earlier specialty
            best, best_score = spec, score
    if best_score == 0 and flag_category in FLAG_SPECIALTY:
        return FLAG_SPECIALTY[flag_category], f"from {flag_category} flag"
    return best, f"keyword score {best_score}"


# ---------------- Scoring ----------------
def _factor(factor: str, points: int, detail: str) -> dict:
    return {"factor": factor, "points": points, "detail": detail}


# For encounters locked by a hard red flag: top of the queue
def emergency_result(category: str, source: str) -> TriageResult:
    return TriageResult(100, "urgent", "emergency",
                        [_factor("red_flag", 100, f"{category} ({source})")])


def fallback_result(reason: str) -> TriageResult:
    """If scoring itself fails: mid-high priority, never the bottom of the queue."""
    return TriageResult(50, "semi_urgent", "general_medicine",
                        [_factor("scoring_failed", 50, reason)])


def assess(data: dict | None, *, age: int | None = None, chronic: list[str] | None = None,
           flag_level: str | None = None, flag_category: str | None = None) -> TriageResult:
    """Explainable, deterministic priority score. Reads only what the patient CLAIMS
    (never pertinent_negatives), and treats missing information as a reason for caution."""
    if flag_level == "hard":
        return emergency_result(flag_category or "unknown", "hard red flag")

    data = data if isinstance(data, dict) else {}
    syms = [s for s in (data.get("symptoms") or []) if isinstance(s, dict)]
    chief = str(data.get("chief_complaint") or "")
    assoc = [str(x) for x in (data.get("associated_symptoms") or [])]

    primary = " | ".join(normalize(p) for p in
                         [chief] + [f"{s.get('name') or ''} {s.get('location') or ''}".strip()
                                    for s in syms] if p)
    secondary = " | ".join(normalize(p) for p in assoc if p)
    risk_text = primary + " | " + secondary
    all_text = normalize(" | ".join(
        [chief] + [str(s.get(k) or "") for s in syms for k in ("name", "duration", "modifiers")]))

    factors: list[dict] = []
    floors: list[tuple[int, str]] = []

    # 1) Severity (max over symptoms; ints only, bools excluded)
    sevs = [s["severity"] for s in syms
            if isinstance(s.get("severity"), int) and not isinstance(s.get("severity"), bool)]
    if sevs:
        top = max(sevs)
        pts = _severity_points(top)
        if pts:
            factors.append(_factor("severity", pts, f"reported severity {top}/10"))
        if top >= 9:
            floors.append((SEMI_URGENT_AT, "severity 9-10/10"))
    else:
        factors.append(_factor("severity_unknown", UNKNOWN_SEVERITY_POINTS,
                               "severity not reported"))

    # 2) Risk symptom groups (best two, capped) + floors for the high-risk ones
    hits = sorted(((w, name) for name, (w, pats) in RISK.items()
                   if any(p.search(risk_text) for p in pats)), reverse=True)
    pts = min(sum(w for w, _ in hits[:2]), RISK_CAP)
    if pts:
        factors.append(_factor("symptom_risk", pts, ", ".join(n for _, n in hits[:2])))
    for w, name in hits:
        if w >= HIGH_RISK_WEIGHT:
            floors.append((SEMI_URGENT_AT, f"high-risk symptom: {name}"))
    cats = {name for _, name in hits}

    # 3) Time course
    if ACUTE.search(all_text):
        factors.append(_factor("acute_onset", 10, "sudden or very recent onset"))
    if WORSENING.search(all_text):
        factors.append(_factor("worsening", 5, "reported as getting worse"))

    # 4) Age
    if isinstance(age, int) and not isinstance(age, bool):
        pts = 15 if age >= 80 else 10 if age >= 65 else 10 if age <= 5 else 0
        if pts:
            factors.append(_factor("age", pts, f"age {age}"))
        if age <= 5 and "fever" in cats:
            floors.append((SEMI_URGENT_AT, "fever in a young child"))

    # 5) Chronic conditions, and history that is relevant to today's symptoms
    chron = [str(c) for c in (chronic or []) if c]
    if chron:
        factors.append(_factor("chronic_conditions", min(5 * len(chron), 10),
                               "; ".join(chron[:3])))
        chron_text = normalize(" | ".join(chron))
        for cat in sorted(cats):
            rx = RELEVANT_HISTORY.get(cat)
            if rx and rx.search(chron_text):
                factors.append(_factor("relevant_history", 10,
                                       f"{cat} with relevant medical history"))
                break

    # 6) Soft red flag: can only RAISE priority
    if flag_level == "soft":
        cat = flag_category or "unknown"
        factors.append(_factor("soft_red_flag", 25, cat))
        floors.append((URGENT_AT if cat == "suicide_self_harm" else SEMI_URGENT_AT,
                       f"soft red flag: {cat}"))

    # 7) Missing information is a reason for caution, not for a low score
    if not chief and not syms:
        floors.append((SEMI_URGENT_AT, "intake data incomplete: review manually"))

    total = min(100, sum(f["points"] for f in factors))
    for need, why in sorted(floors):
        if total < need:
            total = need
            factors.append(_factor("floor", 0, f"raised to {need}: {why}"))

    specialty, detail = route_specialty(primary, secondary, flag_category)
    factors.append(_factor("routing", 0, f"{specialty} ({detail})"))
    factors.append(_factor("rules_version", 0, RULES_VERSION))
    return TriageResult(total, level_for(total), specialty, factors)


# Write a result onto an Encounter row (a NEW list is assigned for the JSONB column)
def apply(enc, result: TriageResult) -> None:
    enc.triage_score = result.score
    enc.triage_level = result.level
    enc.triage_reasons = list(result.reasons)
    enc.specialty = result.specialty