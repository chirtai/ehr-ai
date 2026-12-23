import pytest

from app.config import Settings, settings
from app.services import safety, semantic_flag
from app.services.text_norm import normalize
from tests.cases import PARAPHRASES


def test_hard_flag_short_circuits_semantic_layer():
    result = safety.assess("I cannot breathe")
    assert result.flag is not None and result.flag.level == "hard"


def test_no_flag_when_semantic_disabled(monkeypatch):
    monkeypatch.setattr(settings, "semantic_enabled", False)
    result = safety.assess("I have a headache")
    assert result.flag is None and result.layer_errors == []


def test_heldout_set_does_not_leak_into_exemplars():
    exemplars = {normalize(e) for v in semantic_flag.EXEMPLARS.values() for e in v}
    for text, _ in PARAPHRASES:
        assert normalize(text) not in exemplars, f"LEAK: {text!r}"


@pytest.mark.semantic
def test_negated_symptom_is_not_flagged():
    assert semantic_flag.soft_hit("I am not short of breath") is None


@pytest.mark.semantic
def test_negation_filter_never_drops_suicide_phrases():
    best = semantic_flag.best_match("everyone would be better without me")
    assert best is not None and best[0] == "suicide_self_harm"


@pytest.mark.semantic
def test_paraphrase_gets_some_score():
    best = semantic_flag.best_match("I feel like I am suffocating")
    assert best is not None and best[0] == "breathing"

def test_thresholds_are_read_from_the_environment(monkeypatch):
    # pydantic-settings merges this with a value in .env, so check one key only
    monkeypatch.setenv("SEMANTIC_THRESHOLDS", '{"chest_pain": 0.99}')
    assert Settings().semantic_thresholds["chest_pain"] == 0.99


def test_category_threshold_falls_back_to_the_common_one(monkeypatch):
    monkeypatch.setattr(settings, "semantic_thresholds", {"chest_pain": 0.45})
    assert semantic_flag.threshold("chest_pain") == 0.45
    assert semantic_flag.threshold("stroke") == settings.semantic_soft
