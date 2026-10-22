import pytest

from app.services.red_flag import check_rules
from tests.cases import NEGATIVES, POSITIVES


@pytest.mark.parametrize("text,category", POSITIVES)
def test_red_flags_detected(text, category):
    result = check_rules(text)
    assert result is not None, f"MISSED red flag: {text!r}"
    assert result.category == category, f"{text!r}: got {result.category}"
    assert result.level == "hard"


@pytest.mark.parametrize("text", NEGATIVES)
def test_no_false_alarm(text):
    result = check_rules(text)
    assert result is None, f"False alarm on {text!r}: {result.category} via {result.matched!r}"


def test_suicide_message_differs_from_emergency_message():
    assert check_rules("I want to die").message != check_rules("severe chest pain").message