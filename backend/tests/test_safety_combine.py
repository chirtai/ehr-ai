"""Truth table of the policy that merges layers A-C with the LLM layer (safety.combine)."""
import pytest

from app.config import settings
from app.services import safety
from app.services.llm_safety import Judgement
from app.services.red_flag import Flag, soft_message


def flag(level, source, category="chest_pain"):
    return Flag(category, level, source, "matched", "msg")


RULE = flag("hard", "regex")
EMBEDDING = flag("soft", "semantic", "breathing")
LLM_HARD = flag("hard", "llm", "stroke")
LLM_SOFT = flag("soft", "llm", "stroke")


def test_nothing_found():
    assert safety.combine("x", None, Judgement("no")) is None


def test_llm_hard_wins_over_soft_embedding():
    assert safety.combine("x", EMBEDDING, Judgement("yes", LLM_HARD)) is LLM_HARD


def test_first_soft_flag_keeps_its_category():
    assert safety.combine("x", EMBEDDING, Judgement("uncertain", LLM_SOFT)) is EMBEDDING


def test_llm_alone_can_raise_the_alarm():
    assert safety.combine("x", None, Judgement("yes", LLM_HARD)) is LLM_HARD
    assert safety.combine("x", None, Judgement("uncertain", LLM_SOFT)) is LLM_SOFT


def test_clear_llm_no_removes_an_embedding_warning():
    assert safety.combine("x", EMBEDDING, Judgement("no")) is None


@pytest.mark.parametrize("category", ["suicide_self_harm", "overdose"])
def test_llm_no_never_removes_a_self_harm_or_overdose_warning(category):
    warning = flag("soft", "semantic", category)
    assert safety.combine("x", warning, Judgement("no")) is warning


@pytest.mark.parametrize("judgement", [
    Judgement("no", evidence="shortness of breath"),      # contradicts itself
    Judgement("uncertain"),                               # no grounded evidence, but not a "no"
    None,                                                 # the LLM could not run
])
def test_embedding_warning_stays_without_a_clear_no(judgement):
    assert safety.combine("x", EMBEDDING, judgement) is EMBEDDING


def test_removing_embedding_warnings_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "llm_semantic_dismiss", False)
    assert safety.combine("x", EMBEDDING, Judgement("no")) is EMBEDDING


def test_rule_stays_locked_when_llm_agrees_or_is_unsure():
    assert safety.combine("x", RULE, Judgement("yes", LLM_HARD)) is RULE
    assert safety.combine("x", RULE, Judgement("uncertain", LLM_SOFT)) is RULE
    assert safety.combine("x", RULE, Judgement("uncertain")) is RULE      # no grounded evidence


def test_rule_stays_locked_when_llm_is_unavailable():
    assert safety.combine("x", RULE, None) is RULE


def test_llm_unavailable_keeps_the_earlier_layers_only():
    assert safety.combine("x", EMBEDDING, None) is EMBEDDING
    assert safety.combine("x", None, None) is None


# ---------------- the LLM may turn a rule lock into a warning ----------------
def test_llm_no_turns_a_rule_lock_into_a_warning():
    out = safety.combine("I nearly fainted", flag("hard", "regex", "consciousness"), Judgement("no"))
    assert out.level == "soft" and out.category == "consciousness" and out.source == "regex"
    assert out.message == soft_message("consciousness") and "lock lifted" in out.matched


def test_downgrade_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "llm_rule_downgrade", False)
    assert safety.combine("I nearly fainted", RULE, Judgement("no")) is RULE


@pytest.mark.parametrize("category, message", [
    ("suicide_self_harm", "I want to die"),
    ("suicide_self_harm", "I do not want to live"),                      # "not" is part of the match
    ("suicide_self_harm", "I am not suicidal. I want to die"),
    ("suicide_self_harm", "I am not suicidal but I took too many pills"),
    ("overdose", "I think I took an overdose"),
])
def test_llm_no_is_not_enough_without_a_clear_denial(category, message):
    rule = flag("hard", "regex", category)
    assert safety.combine(message, rule, Judgement("no")) is rule


@pytest.mark.parametrize("category, message", [
    ("suicide_self_harm", "I am not suicidal"),
    ("suicide_self_harm", "no thoughts of hurting myself"),
    ("overdose", "I did not overdose"),
])
def test_denied_self_harm_or_overdose_can_be_downgraded(category, message):
    rule = flag("hard", "regex", category)
    assert safety.combine(message, rule, Judgement("no")).level == "soft"


def test_llm_no_that_quotes_a_warning_sign_does_not_lift_the_lock():
    rule = flag("hard", "regex", "breathing")
    message = "no chest pain and shortness of breath"
    assert safety.combine(message, rule, Judgement("no", evidence="shortness of breath")) is rule
    assert safety.combine(message, None, Judgement("no", evidence="shortness of breath")) is None
