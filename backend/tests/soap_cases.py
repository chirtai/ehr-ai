from types import SimpleNamespace as NS


def enc(**kw):
    base = dict(
        triage_score=25, triage_level="normal", specialty="neurology",
        triage_reasons=[{"factor": "severity", "points": 20, "detail": "reported severity 8/10"},
                        {"factor": "rules_version", "points": 0, "detail": "rules-v1"}],
        red_flag_level=None, red_flag_type=None, red_flag_source=None, status="waiting")
    base.update(kw)
    return NS(**base)


CTX = {"age": 45, "sex": "M", "chronic": ["Hypertension"], "surgeries": ["Appendectomy (2005)"],
       "family": [], "allergies": ["Penicillin - Hives"]}

DATA = {"chief_complaint": "headache",
        "symptoms": [{"name": "headache", "duration": "3 days", "severity": 8},
                     {"name": "nausea", "severity": 2}],
        "associated_symptoms": [], "pertinent_negatives": ["fever"],
        "current_medications": [], "medications_none": True}

FIRST = "i have headache for 3 days"

# (label, data, ctx, first message) used by scripts/eval_soap.py
CASES = [
    ("headache", DATA, CTX, FIRST),
    ("cough, asthma",
     {"chief_complaint": "cough",
      "symptoms": [{"name": "cough", "duration": "2 weeks", "severity": 4, "location": "chest"}],
      "associated_symptoms": ["wheezing"], "pertinent_negatives": ["fever", "blood in sputum"],
      "current_medications": ["salbutamol inhaler"]},
     {"age": 71, "sex": "F", "chronic": ["Asthma"], "surgeries": [], "family": [],
      "allergies": []}, "cough for two weeks"),
    ("rash",
     {"symptoms": [{"name": "rash", "severity": 2}], "current_medications": []},
     {"age": 25, "sex": "F", "chronic": [], "surgeries": [], "family": [], "allergies": []},
     "rash on my arm"),
]