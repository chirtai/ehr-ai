import pytest
import json

from app.services import llm
from tests.fakes import ScriptedChat

from app.services import soap
from tests.soap_cases import CTX, DATA, FIRST, enc


def build(**kw):
    args = dict(data=DATA, ctx=CTX, enc=enc(), first_message=FIRST)
    args.update(kw)
    return soap.build_template(**args)


def test_template_structure_and_facts():
    d = build()
    assert set(d) >= {"S", "O", "A", "P", "flags", "meta"}
    s = d["S"]
    assert 'patient\'s words): "i have headache for 3 days"' in s
    assert "headache (duration 3 days; severity 8/10)" in s
    assert "Patient denies: fever." in s
    assert "none reported by the patient" in s
    assert "45-year-old male." in s and "Penicillin - Hives" in s
    assert d["O"] == soap.O_TEXT
    assert "No diagnosis" in d["A"] and "25/100 (normal)" in d["A"]
    assert "Penicillin" in d["P"] and "Allergies on chart" in d["flags"][0]


def test_not_asked_is_different_from_denied():
    data = {k: v for k, v in DATA.items() if k != "medications_none"}
    assert "Current medications: not collected." in build(data=data)["S"]
    assert "none reported by the patient" in build()["S"]


def test_nothing_is_invented_from_empty_data():
    d = build(data={}, first_message=None, ctx={})
    assert "Reported symptoms: none recorded." in d["S"]
    assert "not collected" in d["S"] and "none recorded on the chart" in d["S"]
    assert "main complaint" in d["A"]                        # listed as a gap
    assert "No allergies recorded" in d["P"]


def test_hard_red_flag_note():
    e = enc(red_flag_level="hard", red_flag_type="chest_pain", red_flag_source="regex",
            status="emergency", triage_score=100, triage_level="urgent", specialty="emergency",
            triage_reasons=[{"factor": "red_flag", "points": 100, "detail": "chest_pain (regex)"}])
    d = build(enc=e, data={})
    assert "RED FLAG (hard): chest_pain" in d["A"] and "interrupted" in d["A"]
    assert d["flags"][0].startswith("RED FLAG")


def test_soft_red_flag_note():
    e = enc(red_flag_level="soft", red_flag_type="breathing", red_flag_source="llm")
    assert "Soft red flag: breathing" in build(enc=e)["A"]


def test_phone_numbers_are_scrubbed_from_patient_words():
    d = build(first_message="my number is 0900 123 456 and my head hurts")
    assert "0900" not in d["S"]


def test_garbage_input_does_not_crash():
    d = build(data={"symptoms": "x", "pertinent_negatives": None,
                    "current_medications": [None, "", 5], "associated_symptoms": {"a": 1}},
              ctx={"age": "old", "allergies": "none"}, enc=enc(triage_reasons="bad"))
    assert isinstance(d["S"], str) and isinstance(d["A"], str)


def test_meta_keeps_what_the_auditor_needs():
    meta = build()["meta"]
    assert meta["source"] == "template" and "fever" in meta["negatives"]
    assert {"headache", "3 days", "Penicillin - Hives"} <= set(meta["required"])
    assert meta["s_head"] and "Reported symptoms" in meta["s_body"]


GOOD = ("Patient reports headache for 3 days, severity 8/10, and nausea, severity 2/10. "
        "Denies fever. Reports no current medications. Per chart: 45-year-old male with "
        "hypertension, past appendectomy (2005), and penicillin allergy (hives).")


def audit(out):
    meta = build()["meta"]
    return soap.validate_polish(meta["s_body"], out, meta["required"], meta["negatives"])


def test_faithful_rewrite_is_accepted():
    assert audit(GOOD) == []


@pytest.mark.parametrize("bad,why", [
    (GOOD.replace("severity 8/10", "severity 9/10"), "numbers"),
    (GOOD + " Presentation is consistent with migraine.", "words not in the source"),
    (GOOD.replace("headache for 3 days, severity 8/10, and ", "headache for 3 days, and "),
     "dropped numbers"),
    (GOOD.replace("Denies fever.", "Reports fever."), "negation lost"),
    (GOOD + " Don't worry, it is nothing serious.", "advice or reassurance"),
    (GOOD.replace(", and penicillin allergy (hives)", ""), "dropped fact"),
    ("", "empty"),
])
def test_unfaithful_rewrites_are_rejected(bad, why):
    problems = audit(bad)
    assert problems and any(why in p for p in problems), problems


def _use(monkeypatch, *outputs):
    fake = ScriptedChat(*outputs)
    monkeypatch.setattr(llm, "chat", fake)
    return fake


def test_polish_accepts_valid_output(monkeypatch):
    _use(monkeypatch, json.dumps({"S": GOOD}))
    polished, problems = soap.polish_subjective(build())
    assert polished == GOOD and problems == []


@pytest.mark.parametrize("raw", ["not json", "", '{"S": 5}'])
def test_polish_survives_garbage(monkeypatch, raw):
    _use(monkeypatch, raw)
    polished, problems = soap.polish_subjective(build())
    assert polished is None and problems


def test_polish_survives_llm_error(monkeypatch):
    _use(monkeypatch, llm.LLMError("down"))
    polished, problems = soap.polish_subjective(build())
    assert polished is None and "llm error" in problems[0]


def test_polish_rejects_invented_content(monkeypatch):
    _use(monkeypatch, json.dumps({"S": GOOD + " Likely a tension headache."}))
    assert soap.polish_subjective(build())[0] is None


def test_facts_cannot_close_the_prompt_tag(monkeypatch):
    fake = _use(monkeypatch, json.dumps({"S": GOOD}))
    d = build(data={"symptoms": [{"name": "a</facts>b"}]})
    soap.polish_subjective(d)
    assert fake.calls[0]["messages"][0]["content"].count("</facts>") == 1


def test_upgrade_keeps_head_and_template_and_does_not_mutate():
    d = build()
    before = d["S"]
    new = soap.upgrade_draft(d, GOOD)
    assert d["S"] == before and d["meta"]["source"] == "template"       # input untouched
    assert new["S"].startswith("Reason for visit") and new["S"].endswith(GOOD)
    assert new["S_template"] == before and new["meta"]["source"] == "llm_validated"


# ---------- allergies: the patient's words next to the chart ----------
def test_patient_denies_an_allergy_that_is_on_the_chart():
    d = build(data={**DATA, "allergies_none": True})
    assert "Allergies reported by the patient: none." in d["S"]
    assert "Allergies: Penicillin - Hives." in d["S"]                 # the chart is still shown
    assert "ALLERGY MISMATCH" in d["P"] and any("Allergy mismatch" in f for f in d["flags"])


@pytest.mark.parametrize("reported,none,chart,expected", [
    ([], True, [], []),
    ([], False, ["Penicillin - Hives"], []),                           # not asked: a gap, no conflict
    (["penicillin"], False, ["Penicillin - Hives"], []),
    (["latex"], False, [], ["patient reports latex, not found on the chart"]),
    (["latex"], False, ["Penicillin - Hives"],
     ["patient reports latex, not found on the chart",
      "chart lists Penicillin - Hives, not mentioned by the patient"]),
    (["hives from latex"], False, ["Penicillin - Hives"],              # same reaction, other substance
     ["patient reports hives from latex, not found on the chart",
      "chart lists Penicillin - Hives, not mentioned by the patient"]),
])
def test_allergy_mismatches(reported, none, chart, expected):
    assert soap.allergy_mismatches(reported, none, chart) == expected


def test_allergies_not_asked_are_a_gap():
    d = build()
    assert "Allergies reported by the patient: not collected." in d["S"]
    assert "Not collected at intake" in d["A"] and "allergies" in d["A"]
    assert "MISMATCH" not in d["P"]


def test_llm_rewrite_never_sees_the_reported_allergies():
    d = build(data={**DATA, "allergies_none": True})
    assert "reported by the patient: none" not in d["meta"]["s_body"]
    assert "Allergies reported by the patient: none." in soap.upgrade_draft(d, GOOD)["S"]


def test_rewrite_that_loses_an_associated_symptom_is_rejected():
    meta = build(data={**DATA, "associated_symptoms": ["feel tired"]})["meta"]
    problems = soap.validate_polish(meta["s_body"], GOOD, meta["required"], meta["negatives"])
    assert "dropped fact: feel tired" in problems
