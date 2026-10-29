import json
from types import SimpleNamespace as NS

import pytest

from app.services import triage
from app.services.triage import LEVEL_ORDER, assess
from tests.triage_cases import CASES, D, S


def run(case):
    _, data, age, chronic, flag_level, flag_cat, _ = case
    return assess(data, age=age, chronic=chronic, flag_level=flag_level, flag_category=flag_cat)


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_no_under_triage(case):
    got = run(case)
    assert LEVEL_ORDER[got.level] >= LEVEL_ORDER[case[6]], (
        f"UNDER-TRIAGE: {case[0]}: got {got.level} ({got.score}), expected >= {case[6]}")


# ---------- safety properties ----------
def test_empty_data_is_never_normal():
    assert assess({}).level != "normal"
    assert assess(None).level != "normal"


def test_high_risk_symptom_has_a_floor_even_when_rated_mild():
    r = assess(D("chest pain", [S("chest pain", severity=1)]))
    assert r.level != "normal"


def test_severity_is_monotonic():
    low = assess(D("headache", [S("headache", severity=3)]))
    high = assess(D("headache", [S("headache", severity=9)]))
    assert high.score >= low.score


def test_soft_flag_never_lowers_priority():
    data = D("headache", [S("headache", severity=5)])
    assert assess(data, flag_level="soft", flag_category="chest_pain").score >= assess(data).score


def test_soft_self_harm_flag_is_urgent():
    assert assess({}, flag_level="soft", flag_category="suicide_self_harm").level == "urgent"


def test_denied_symptoms_are_not_counted():
    data = D("headache", [S("headache", severity=3)])
    data["pertinent_negatives"] = ["chest pain", "shortness of breath"]
    assert assess(data).level == "normal"


def test_hard_flag_goes_to_top():
    r = assess({}, flag_level="hard", flag_category="chest_pain")
    assert r.score == 100 and r.level == "urgent" and r.specialty == "emergency"


def test_missing_severity_is_not_treated_as_zero():
    with_sev = assess(D("rash", [S("rash", severity=0)]))
    without = assess(D("rash", [S("rash")]))
    assert without.score > with_sev.score


def test_garbage_input_does_not_crash():
    r = assess({"symptoms": None, "chief_complaint": 5,
                "associated_symptoms": "x"}, age="old", chronic=None)
    assert 0 <= r.score <= 100
    r = assess({"symptoms": [{"name": None, "severity": "high"}, "oops"]})
    assert 0 <= r.score <= 100


def test_score_is_bounded_and_reasons_are_json():
    data = D("chest pain", [S("chest pain", duration="sudden, worsening", severity=10),
                            S("shortness of breath", severity=10)],
             ["fainting", "vomiting", "fever"])
    r = assess(data, age=85, chronic=["Hypertension", "Diabetes", "Asthma"],
               flag_level="soft", flag_category="chest_pain")
    assert r.score == 100 and r.level == "urgent"
    json.dumps(r.reasons)


# ---------- routing ----------
@pytest.mark.parametrize("name,assoc,expected", [
    ("chest pain", [], "cardiology"),
    ("cough", [], "respiratory"),
    ("shortness of breath", [], "respiratory"),
    ("headache", ["nausea"], "neurology"),          # primary symptom outweighs associated one
    ("abdominal pain", ["vomiting"], "gastroenterology"),
    ("sore throat", [], "ent"),
    ("back pain", [], "musculoskeletal"),
    ("rash", [], "dermatology"),
    ("painful urination", [], "urology"),
    ("feeling very anxious", [], "mental_health"),
    ("tiredness", [], "general_medicine"),
])
def test_specialty_routing(name, assoc, expected):
    assert assess(D(name, [S(name)], assoc)).specialty == expected


def test_flag_decides_specialty_only_when_keywords_do_not():
    assert assess({}, flag_level="soft", flag_category="suicide_self_harm").specialty == "mental_health"


# ---------- storing ----------
def test_apply_writes_all_fields():
    enc = NS()
    triage.apply(enc, assess(D("chest pain", [S("chest pain", severity=8)]), age=60))
    assert enc.triage_score > 0 and enc.triage_level and enc.specialty == "cardiology"
    assert isinstance(enc.triage_reasons, list) and enc.triage_reasons


def test_fallback_is_never_bottom_of_queue():
    r = triage.fallback_result("boom")
    assert r.level == "semi_urgent" and r.score >= triage.SEMI_URGENT_AT