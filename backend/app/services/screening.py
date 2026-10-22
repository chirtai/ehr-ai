from app.services.red_flag import Flag, crisis_message, emergency_message

QUESTIONS = [
    {"id": "chest_pain",
     "text": "Do you have chest pain, pressure, or tightness right now?"},
    {"id": "breathing",
     "text": "Are you having severe trouble breathing?"},
    {"id": "bleeding",
     "text": "Are you vomiting blood, coughing up blood, or passing black or bloody stool?"},
    {"id": "stroke",
     "text": "Do you have sudden weakness or numbness, trouble speaking, or a drooping face?"},
    {"id": "consciousness",
     "text": "Have you fainted, or had a seizure?"},
    {"id": "anaphylaxis",
     "text": "Is your face, tongue, or throat swelling after food, medicine, or a sting?"},
    {"id": "overdose",
     "text": "Have you taken too much of any medicine, or swallowed something harmful?"},
    {"id": "suicide_self_harm",
     "text": "Are you having thoughts of harming yourself or ending your life?"},
]
_IDS = {q["id"] for q in QUESTIONS}


def evaluate(answers: dict[str, bool]) -> Flag | None:
    if set(answers) != _IDS:
        raise ValueError("Please answer every safety question.")
    yes = [q["id"] for q in QUESTIONS if answers[q["id"]]]
    if not yes:
        return None
    cat = "suicide_self_harm" if "suicide_self_harm" in yes else yes[0]
    msg = crisis_message() if cat == "suicide_self_harm" else emergency_message()
    return Flag(cat, "hard", "screening", "answered yes", msg)