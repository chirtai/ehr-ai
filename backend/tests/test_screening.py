import pytest

from app.services import screening

ALL_NO = {q["id"]: False for q in screening.QUESTIONS}


def test_all_no_gives_no_flag():
    assert screening.evaluate(ALL_NO) is None


def test_yes_locks_session():
    f = screening.evaluate(dict(ALL_NO, chest_pain=True))
    assert f.category == "chest_pain" and f.level == "hard" and f.source == "screening"


def test_self_harm_takes_priority():
    f = screening.evaluate(dict(ALL_NO, chest_pain=True, suicide_self_harm=True))
    assert f.category == "suicide_self_harm"


def test_missing_answers_rejected():
    with pytest.raises(ValueError):
        screening.evaluate({"chest_pain": False})