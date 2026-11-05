import difflib
import re
import unicodedata
from dataclasses import dataclass, field


def _norm(s: str) -> str:
    # Same rule as terminology.norm_term, kept local so this module has no dependencies
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


# ---------------- Allergy check (DEMO DATA: not reviewed by a pharmacist) ----------------
# words   = how a patient or chart may name the class
# members = ingredients treated as belonging to it. Deliberately CONSERVATIVE: an allergy to
#           any member warns for every member (over-warning is safer than missing one).
CLASSES = {
    "penicillin": {
        "words": ["penicillin", "penicillins"],
        "members": ["penicillin", "benzylpenicillin", "phenoxymethylpenicillin", "amoxicillin",
                    "ampicillin", "flucloxacillin", "cloxacillin", "dicloxacillin", "oxacillin",
                    "piperacillin", "ticarcillin"]},
    "cephalosporin": {
        "words": ["cephalosporin", "cephalosporins"],
        "members": ["cefalexin", "cephalexin", "cefazolin", "cefuroxime", "cefaclor", "cefixime",
                    "cefdinir", "cefpodoxime", "ceftriaxone", "cefotaxime", "ceftazidime",
                    "cefepime"]},
    "sulfonamide": {
        "words": ["sulfa", "sulpha", "sulfonamide", "sulfonamides"],
        "members": ["sulfamethoxazole", "sulfadiazine", "sulfasalazine", "cotrimoxazole",
                    "co trimoxazole", "trimethoprim sulfamethoxazole"]},
    "nsaid": {
        "words": ["nsaid", "nsaids"],
        "members": ["ibuprofen", "naproxen", "diclofenac", "ketoprofen", "indomethacin",
                    "meloxicam", "celecoxib", "etoricoxib", "piroxicam", "ketorolac",
                    "mefenamic acid", "aspirin"]},
    "macrolide": {
        "words": ["macrolide", "macrolides"],
        "members": ["azithromycin", "clarithromycin", "erythromycin"]},
    "fluoroquinolone": {
        "words": ["fluoroquinolone", "fluoroquinolones", "quinolone", "quinolones"],
        "members": ["ciprofloxacin", "levofloxacin", "moxifloxacin", "ofloxacin"]},
}

# canonical ingredient -> brand names and aliases (also unreviewed)
SYNONYMS = {
    "paracetamol": ["acetaminophen", "panadol", "tylenol", "efferalgan", "hapacol"],
    "ibuprofen": ["brufen", "advil", "nurofen"],
    "aspirin": ["acetylsalicylic acid", "aspegic"],
    "diclofenac": ["voltaren"],
    "amoxicillin": ["amoxil", "augmentin", "co amoxiclav"],
    "cefalexin": ["cephalexin", "keflex"],
    "azithromycin": ["zithromax"],
    "ciprofloxacin": ["cipro"],
}

# Words that appear in many drug names but say nothing about the active ingredient
_STOP = set("""oral tablet tablets capsule capsules injection injectable solution suspension
cream ointment topical extended release delayed chewable syrup drops spray patch gel drug drugs
allergy allergic medicine medicines medication antibiotic antibiotics reaction with from
ophthalmic intravenous unit""".split())

_KNOWN = ({m for c in CLASSES.values() for m in c["members"]}
          | set(SYNONYMS) | {s for v in SYNONYMS.values() for s in v})


def _expand(text: str) -> str:
    """Pad with spaces and add every alias of any group found, so brand names match."""
    t = f" {_norm(text)} "
    extra = []
    for canon, syns in SYNONYMS.items():
        if any(f" {x} " in t for x in [canon, *syns]):
            extra += [canon, *syns]
    return t + " ".join(extra) + " " if extra else t


def _significant_words(text: str) -> set[str]:
    return {w for w in text.split() if len(w) >= 4 and w not in _STOP}


def _classes_of(allergy_text: str) -> list[str]:
    out = []
    for name, c in CLASSES.items():
        if any(f" {w} " in allergy_text for w in c["words"]) or \
           any(f" {m} " in allergy_text for m in c["members"]):
            out.append(name)
    return out


@dataclass
class AllergyCheck:
    status: str                       # conflict | clear | not_checked
    warnings: list[dict] = field(default_factory=list)
    note: str = ""


def check_allergy(drug: str, ingredient_names: list[str], allergies: list[str]) -> AllergyCheck:
    """Compare a drug (text + RxNorm ingredient names when known) with the patient's allergies.

    "clear" only means: no conflict found by THIS limited check. "not_checked" means the
    drug was not recognised, so nothing can be said. Never present either as a guarantee.
    """
    drug_text = _expand(" ".join([drug, *ingredient_names]))
    drug_words = _significant_words(drug_text)
    allergies = [a.strip() for a in allergies if a and a.strip()]
    warnings = []
    for a in allergies:
        at = _expand(a)
        direct = _significant_words(at) & drug_words
        if direct:
            warnings.append({"allergy": a, "type": "ingredient",
                             "detail": f"'{a}' is on the allergy list and '{drug}' appears to "
                                       f"contain the same ingredient ({', '.join(sorted(direct))})"})
            continue
        for cls in _classes_of(at):
            members = CLASSES[cls]["members"] + CLASSES[cls]["words"]
            if any(f" {m} " in drug_text for m in members):
                warnings.append({"allergy": a, "type": "class",
                                 "detail": f"'{a}' is on the allergy list; '{drug}' appears to "
                                           f"belong to the same drug class ({cls})"})
                break
    if warnings:
        return AllergyCheck("conflict", warnings, "Possible allergy conflict. Clinician decides.")
    recognised = bool(ingredient_names) or any(f" {k} " in drug_text for k in _KNOWN)
    if not recognised:
        return AllergyCheck("not_checked", [], "Drug not recognised by the automated check: "
                            "verify allergies manually.")
    if not allergies:
        return AllergyCheck("clear", [], "No allergies on the chart: confirm with the patient.")
    return AllergyCheck("clear", [], "No conflict found by the automated check (limited data, "
                                     "not a guarantee).")


# ---------------- Measuring how much the clinician changed the AI draft ----------------
SECTIONS = ("S", "O", "A", "P")


def edit_stats(draft: dict, final: dict) -> dict:
    sims, changed = {}, []
    for k in SECTIONS:
        a, b = str(draft.get(k) or ""), str(final.get(k) or "")
        sims[k] = round(difflib.SequenceMatcher(None, a, b, autojunk=False).ratio(), 3) \
            if (a or b) else 1.0
        if a.strip() != b.strip():
            changed.append(k)
    return {"similarity": sims, "changed": changed,
            "overall": round(sum(sims.values()) / len(SECTIONS), 3)}


# ---------------- Conditions for signing ----------------
def validate_sign(final: dict | None, o_placeholder: str, n_diagnoses: int,
                  deferred: bool) -> list[str]:
    problems = []
    if not final:
        problems.append("The SOAP note has not been saved yet")
    else:
        for k in SECTIONS:
            if not str(final.get(k) or "").strip():
                problems.append(f"Section {k} is empty")
        if _norm(str(final.get("O") or "")) == _norm(o_placeholder):
            problems.append("Section O still holds the automatic placeholder: record the "
                            "examination, or state that none was done")
    if n_diagnoses == 0 and not deferred:
        problems.append("Add at least one ICD-10 diagnosis, or mark the diagnosis as deferred")
    return problems


# ---------------- Queue ordering ----------------
def queue_priority(score: int | None, wait_minutes: float, per_10min: int = 0,
                   cap: int = 20) -> int:
    """Triage score plus an optional waiting-time boost (0 = off) so nobody waits forever.
    An unscored case counts as 50, never as the bottom of the queue."""
    base = 50 if score is None else score
    boost = min(int(wait_minutes // 10) * per_10min, cap) if per_10min > 0 else 0
    return base + boost
