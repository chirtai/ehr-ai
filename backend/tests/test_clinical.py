import pytest

from app.services.clinical import check_allergy, edit_stats, queue_priority, validate_sign

O = "Not yet examined. Vital signs and physical examination to be recorded by the clinician."


@pytest.mark.parametrize("drug,ingredients,allergies,status,kind", [
    ("Amoxicillin 500 MG Oral Capsule", [], ["Penicillin"], "conflict", "class"),
    ("penicillin V", [], ["Penicillin"], "conflict", "ingredient"),
    ("Augmentin 625", [], ["Penicillin"], "conflict", "class"),
    ("amoxicillin", [], ["Amoxicillin"], "conflict", "ingredient"),
    ("Panadol 500mg", [], ["Acetaminophen"], "conflict", "ingredient"),
    ("ibuprofen", [], ["Aspirin"], "conflict", "class"),
    ("Brufen", [], ["NSAIDs"], "conflict", "class"),
    ("ceftriaxone", [], ["cephalosporins"], "conflict", "class"),
    ("Septrin", ["sulfamethoxazole"], ["sulfa drugs"], "conflict", "class"),
    ("some brand", ["metformin"], ["Metformin"], "conflict", "ingredient"),
])
def test_conflicts(drug, ingredients, allergies, status, kind):
    r = check_allergy(drug, ingredients, allergies)
    assert r.status == status and r.warnings[0]["type"] == kind, r


@pytest.mark.parametrize("drug,ingredients,allergies", [
    ("paracetamol", [], ["Penicillin"]),
    ("Panadol", [], ["Penicillin", "Sulfa"]),
    ("metformin 500 MG Oral Tablet", ["metformin"], ["Penicillin"]),
    ("azithromycin", [], ["Penicillin"]),
    ("amoxicillin 500 MG Oral Capsule", [], ["oral steroids"]),   # "oral" must not match
])
def test_no_false_conflict(drug, ingredients, allergies):
    assert check_allergy(drug, ingredients, allergies).status == "clear"


def test_unknown_drug_is_not_checked_not_clear():
    r = check_allergy("zorblax", [], ["Penicillin"])
    assert r.status == "not_checked" and "manually" in r.note


def test_no_allergies_asks_to_confirm():
    r = check_allergy("paracetamol", [], [])
    assert r.status == "clear" and "confirm" in r.note.lower()


def test_blank_allergy_entries_are_ignored():
    assert check_allergy("paracetamol", [], ["", "  "]).status == "clear"


def test_edit_stats():
    d = {"S": "abc def", "O": "x", "A": "same", "P": "p"}
    f = {"S": "abc def ghi", "O": "x", "A": "same", "P": "p"}
    s = edit_stats(d, f)
    assert s["changed"] == ["S"] and s["similarity"]["O"] == 1.0 and s["overall"] < 1.0
    assert edit_stats(d, d)["overall"] == 1.0 and edit_stats({}, {})["overall"] == 1.0


GOOD = {"S": "s", "O": "BP 120/80, lungs clear", "A": "a", "P": "p"}


def test_validate_sign_ok_and_deferred():
    assert validate_sign(GOOD, O, 1, False) == []
    assert validate_sign(GOOD, O, 0, True) == []


@pytest.mark.parametrize("final,n,deferred,expect", [
    (None, 1, False, "not been saved"),
    ({**GOOD, "O": O}, 1, False, "placeholder"),
    ({**GOOD, "O": "  " + O.upper() + " "}, 1, False, "placeholder"),
    ({**GOOD, "P": " "}, 1, False, "Section P is empty"),
    (GOOD, 0, False, "ICD-10"),
])
def test_validate_sign_problems(final, n, deferred, expect):
    assert any(expect in p for p in validate_sign(final, O, n, deferred))


def test_queue_priority():
    assert queue_priority(60, 500) == 60                         # boost off by default
    assert queue_priority(25, 45, per_10min=2) == 33
    assert queue_priority(25, 10_000, per_10min=2, cap=20) == 45
    assert queue_priority(None, 0) == 50
