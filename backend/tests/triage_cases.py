# Labels below are the AUTHOR's guesses, to be replaced by clinician-labelled cases.
# expected = MINIMUM level the system must reach (over-triage is tolerated, under-triage is not).


def S(name, **kw):
    return {"name": name, **kw}


def D(chief, symptoms, assoc=None):
    return {"chief_complaint": chief, "symptoms": symptoms, "associated_symptoms": assoc or []}


# (label, data, age, chronic, flag_level, flag_category, expected_min_level)
CASES = [
    ("headache 3 days sev 8 + nausea",
     D("headache", [S("headache", duration="3 days", severity=8)], ["nausea"]),
     35, [], None, None, "normal"),
    ("chest pain 30 min, hypertension",
     D("chest pain", [S("chest pain", duration="30 minutes", severity=8)]),
     58, ["Hypertension"], None, None, "urgent"),
    ("mild cough 2 weeks",
     D("cough", [S("cough", duration="2 weeks", severity=2)]),
     30, [], None, None, "normal"),
    ("shortness of breath, asthma, elderly",
     D("shortness of breath", [S("shortness of breath", severity=3)]),
     70, ["Asthma"], None, None, "semi_urgent"),
    ("no usable data", {}, 40, [], None, None, "semi_urgent"),
    ("knee pain rated 9",
     D("knee pain", [S("knee pain", duration="2 days", severity=9)]),
     30, [], None, None, "semi_urgent"),
    ("fainting, very old, severity unknown",
     D("fainting", [S("fainting", duration="this morning")]),
     82, [], None, None, "semi_urgent"),
    ("fever in a 3 year old",
     D("fever", [S("fever", duration="1 day", severity=5)]),
     3, [], None, None, "semi_urgent"),
    ("soft self-harm flag, nothing else", {}, 25, [], "soft", "suicide_self_harm", "urgent"),
    ("mild rash",
     D("rash", [S("rash", duration="5 days", severity=2)]),
     25, [], None, None, "normal"),
    ("severe abdominal pain + vomiting",
     D("abdominal pain", [S("abdominal pain", duration="1 day", severity=9)], ["vomiting"]),
     40, [], None, None, "semi_urgent"),
    ("stroke-like symptoms, hypertension",
     D("slurred speech", [S("slurred speech", duration="sudden, 1 hour")]),
     70, ["Hypertension"], None, None, "urgent"),
    ("palpitations 2 days",
     D("palpitations", [S("palpitations", duration="2 days", severity=4)]),
     45, [], None, None, "normal"),
    ("soft breathing flag + sore throat",
     D("sore throat", [S("sore throat", duration="2 days", severity=4)]),
     30, [], "soft", "breathing", "semi_urgent"),
    ("back pain 3 weeks",
     D("back pain", [S("back pain", duration="3 weeks", severity=5)]),
     50, [], None, None, "normal"),
]