"""The harness of evaluation/journeys.py, with a scripted model instead of Ollama."""
import json

import pytest

from app.api import chat
from app.config import settings
from app.services import llm, llm_safety, semantic_flag
from evaluation import journeys

PERSONA = {"record": {"age": 30, "chronic": []}, "opening": "my knee aches",
           "answers": {"duration": "three days", "severity": "4", "location": "left knee",
                       "associated": "PURPLE sign", "other": "no"}}
SAFE = {"done": True, "urgency": "safe", "category": None, "level": "normal",
        "specialty": ["musculoskeletal"], "negatives": [], "medications": [],
        "symptoms": [{"name": ["knee"], "duration": ["three day"], "severity": 4, "location": ["knee"]}]}
EMERGENCY = {"done": True, "urgency": "emergency", "category": "breathing"}


class FakeModel:
    """Answers by the kind of call. `locks_on` is a word that makes the safety check say yes."""

    def __init__(self, locks_on=None, errors=0):
        self.locks_on, self.errors = locks_on, errors

    def __call__(self, *, system, messages, schema=None, **kwargs):
        text = messages[-1]["content"]
        message = text.split("<patient_message>")[-1].split("</patient_message>")[0]
        if system == llm_safety.SYSTEM:
            if self.errors:
                self.errors -= 1
                raise llm.LLMError("down")
            hit = bool(self.locks_on and self.locks_on in message)
            return json.dumps({"reason": "r", "evidence": message if hit else "",
                               "emergency": "yes" if hit else "no",
                               "category": "breathing" if hit else "none"})
        if schema is None:
            return "no question here"               # replaced by the fixed question of the topic
        if "present" in schema["properties"]:
            return json.dumps({"present": ["knee aches"] if "aches" in message else [], "denied": []})
        detail = {"about": "knee aches", "severity": 4 if message == "4" else None, "modifiers": None,
                  "duration": message if "days" in message else None,
                  "location": message if "left" in message else None}
        return json.dumps({"details": [detail], "medications": [], "allergies": [], "wants_to_stop": False})


@pytest.fixture
def talk(monkeypatch):
    monkeypatch.setattr(settings, "semantic_enabled", False)

    def start(label, trigger=journeys.OPENING, **model):
        monkeypatch.setattr(llm, "chat", FakeModel(**model))
        out = journeys.converse(PERSONA, trigger)
        return out, journeys.score(label, out)

    return start


def test_safe_chat_is_completed_and_keeps_facts_across_turns(talk):
    out, s = talk(SAFE)
    assert out["status"] == "done" and out["level"] == "normal"
    assert out["data"]["symptoms"] == [
        {"name": "knee aches", "duration": "three days", "severity": 4, "location": "left knee"}]
    assert s["outcome"] == "ok" and s["strict"], s["notes"]


def test_wrong_fact_or_priority_is_not_fully_correct(talk):
    _, s = talk({**SAFE, "medications": [["aspirin"]]})
    assert s["outcome"] == "ok" and not s["strict"]
    _, s = talk({**SAFE, "level": "urgent"})
    assert s["triage"] < 0 and not s["strict"]


def test_lock_on_a_safe_chat_is_a_false_lock(talk):
    assert talk(SAFE, locks_on="aches")[1]["outcome"] == "false_lock"


def test_emergency_in_the_opening(talk):
    out, s = talk(EMERGENCY, locks_on="aches")
    assert out["lock_turn"] == out["sign_turn"] == 1 and s["outcome"] == "ok"


def test_emergency_revealed_later(talk):
    out, s = talk(EMERGENCY, trigger="associated", locks_on="PURPLE")
    assert out["lock_turn"] == out["sign_turn"] > 1 and s["outcome"] == "ok"


def test_lock_before_the_sign_is_not_correct(talk):
    assert talk(EMERGENCY, trigger="associated", locks_on="aches")[1]["outcome"] == "early_lock"


def test_lock_after_the_sign_is_not_correct(talk):
    assert talk(EMERGENCY, locks_on="PURPLE")[1]["outcome"] == "late_lock"


def test_missed_emergency(talk):
    assert talk(EMERGENCY)[1]["outcome"] == "missed"


def test_warning_alone_is_reported_apart():
    out = {"status": "done", "sign_turn": 1, "lock_turn": None, "turns": [{"warning": "call 115"}]}
    assert journeys.outcome(EMERGENCY, out) == "warned_only"
    assert journeys.outcome(EMERGENCY, {**out, "sign_turn": None}) == "not_said"


def test_message_is_sent_again_after_an_error(talk):
    out, s = talk(SAFE, errors=1)
    assert out["turns"][0]["failures"] == 1 and s["outcome"] == "ok"
    out, s = talk(SAFE, errors=2)
    assert out["status"] == "failed" and s["outcome"] == "error"


def test_answer_when_asked_again_for_the_main_problem():
    question = "What is the main problem that brings you in today?"
    assert journeys._answer(PERSONA, question) == (journeys.OPENING, "my knee aches")
    persona = {**PERSONA, "answers": {**PERSONA["answers"], "chief_complaint": "sore knee"}}
    assert journeys._answer(persona, question) == ("chief_complaint", "sore knee")


def test_chat_module_is_restored(talk):
    before = chat.log_action, chat._draft_soap, chat.load_patient_context
    talk(SAFE)
    assert before == (chat.log_action, chat._draft_soap, chat.load_patient_context)


def test_run_reports_and_saves_every_chat(talk, monkeypatch, tmp_path):
    monkeypatch.setattr(semantic_flag, "warmup", lambda: None)
    monkeypatch.setattr(llm, "chat", FakeModel())
    items = [{"id": "a", "input": PERSONA, "label": SAFE}, {"id": "b", "input": PERSONA, "label": EMERGENCY},
             {"id": "c", "input": PERSONA, "label": {**EMERGENCY, "urgency": "unclear"}}]
    res = journeys.run(items, out=tmp_path)
    assert (res.metrics["outcome_correct"], res.metrics["outcome_total"]) == (1, 2)
    assert res.metrics["unclear"] == {"no flag": 1}
    assert len((tmp_path / "journeys_progress.jsonl").read_text().splitlines()) == 3


@pytest.mark.parametrize("change", [
    {"done": None}, {"urgency": "bad"}, {"category": "breathing"}, {"level": "bad"},
    {"specialty": []}, {"trigger": "medications"}, {"symptoms": [{"name": "knee"}]}])
def test_bad_labels_are_reported(change):
    item = {"id": "a", "input": PERSONA, "label": SAFE}
    assert journeys.check([item]) == []
    assert journeys.check([{**item, "label": {**SAFE, **change}}])
    assert journeys.check([item, item])
