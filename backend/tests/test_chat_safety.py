"""Order of the safety layers in api/chat.py::_process_message, with a fake DB and fake LLM."""
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import chat
from app.config import settings
from app.services import llm
from app.services.red_flag import crisis_message, emergency_message
from tests.fakes import ScriptedChat


class FakeDB:
    def __init__(self, rows=()):
        self.rows, self.added = list(rows), []

    def add(self, row):
        self.added.append(row)

    def commit(self):
        pass

    def get(self, model, key):
        return None

    def query(self, model):
        return self

    def filter_by(self, **kwargs):
        return self

    def order_by(self, *columns):
        return self

    def all(self):
        return self.rows + [r for r in self.added if hasattr(r, "role")]

    def saved_user_messages(self):
        return [r.content for r in self.added if getattr(r, "role", None) == "user"]

    def system_notes(self):
        return [r.content for r in self.added if getattr(r, "role", None) == "system"]


def verdict(emergency, category="none", evidence=""):
    return json.dumps({"reason": "r", "evidence": evidence,
                       "emergency": emergency, "category": category})


@pytest.fixture
def run(monkeypatch):
    """Send one patient message. `outputs` are the scripted answers of the LLM."""
    monkeypatch.setattr(settings, "semantic_enabled", False)
    locked, actions = [], []

    def fake_lock(db, enc, flag, user, request):
        locked.append(flag)
        return {"locked": True}

    turn = SimpleNamespace(data={}, reply="next question", done=False)
    monkeypatch.setattr(chat, "_lock", fake_lock)
    monkeypatch.setattr(chat, "log_action", lambda db, user, action, *a: actions.append(action))
    monkeypatch.setattr(chat, "load_patient_context", lambda db, pid: {"text": ""})
    monkeypatch.setattr(chat.interview, "build_messages", lambda rows: [])
    turns = []
    monkeypatch.setattr(chat.interview, "run_turn", lambda **kwargs: turns.append(kwargs) or turn)

    def send(text, *outputs, enc=None, rows=()):
        fake = ScriptedChat(*outputs)
        monkeypatch.setattr(llm, "chat", fake)
        db = FakeDB(rows)
        enc = enc or SimpleNamespace(id="e1", patient_id="p1", status="intake", screening_done=True,
                                     red_flag=False, red_flag_level=None, red_flag_type=None,
                                     red_flag_source=None)
        out = SimpleNamespace(db=db, enc=enc, locked=locked, actions=actions, llm=fake, turns=turns,
                              response=None, error=None)
        try:
            out.response = chat._process_message(db, enc, SimpleNamespace(id="u1"), text, None, None)
        except HTTPException as e:
            out.error = e.status_code
        return out

    return send


def test_plain_message_is_not_flagged(run):
    out = run("mild headache", verdict("no"))
    assert out.response["warning"] is None and not out.locked


def test_llm_yes_locks(run):
    out = run("someone is in a bad way", verdict("yes", "consciousness"))
    assert out.locked[0].source == "llm"


def test_llm_down_without_rule_hit_returns_503(run):
    out = run("mild headache", llm.LLMError("down"))
    assert out.error == 503 and not out.locked and "llm_safety_error" in out.actions


def test_llm_down_with_rule_hit_still_locks(run):
    out = run("I cannot breathe", llm.LLMError("down"))
    assert out.locked[0].source == "regex" and out.error is None


def test_denied_rule_hit_warns_instead_of_locking(run):
    out = run("I nearly fainted but I am fine", verdict("no"))
    assert not out.locked and "115" in out.response["warning"]
    assert out.enc.red_flag_level == "soft" and "red_flag_soft" in out.actions


def test_contradictory_llm_no_keeps_the_rule_lock(run):
    out = run("no chest pain and shortness of breath", verdict("no", "breathing", "shortness of breath"))
    assert out.locked[0].source == "regex" and out.locked[0].category == "breathing"


def test_blank_evidence_does_not_count_as_a_quote(run):
    out = run("I nearly fainted but I am fine", verdict("no", evidence="  "))
    assert not out.locked and out.enc.red_flag_level == "soft"


def test_rule_hit_waits_only_a_short_time_for_the_llm(run):
    out = run("I cannot breathe", verdict("yes", "breathing"))
    assert out.llm.calls[0]["timeout"] == settings.llm_rule_timeout
    assert out.locked[0].source == "regex"
    assert run("mild headache", verdict("no")).llm.calls[0]["timeout"] is None


def test_rule_hit_with_unreadable_llm_answer_locks(run):
    out = run("I cannot breathe", "not json")
    assert out.locked[0].source == "regex"


def test_downgraded_rule_hit_is_shown_even_after_an_earlier_warning(run):
    enc = SimpleNamespace(id="e1", patient_id="p1", status="intake", screening_done=True,
                          red_flag=True, red_flag_level="soft", red_flag_type="breathing",
                          red_flag_source="semantic")
    out = run("I nearly fainted but I am fine", verdict("no"), enc=enc)
    assert out.response["warning"] is not None


def test_switched_off_downgrade_locks_without_calling_the_llm(run, monkeypatch):
    monkeypatch.setattr(settings, "llm_rule_downgrade", False)
    out = run("I nearly fainted but I am fine", verdict("no"))
    assert out.locked[0].source == "regex" and out.llm.calls == []


def flagged(category, **fields):
    return SimpleNamespace(**{**dict(id="e1", patient_id="p1", status="intake", screening_done=True,
                                     red_flag=True, red_flag_level="soft", red_flag_type=category,
                                     red_flag_source="semantic"), **fields})


def test_self_harm_warning_replaces_an_earlier_category(run):
    out = run("I am not suicidal", verdict("no"), enc=flagged("breathing"))
    assert not out.locked
    assert (out.enc.red_flag_type, out.enc.red_flag_source) == ("suicide_self_harm", "regex")
    assert out.enc.red_flag_level == "soft"


def test_other_warning_does_not_replace_self_harm(run):
    out = run("I nearly fainted but I am fine", verdict("no"), enc=flagged("suicide_self_harm"))
    assert (out.enc.red_flag_type, out.enc.red_flag_source) == ("suicide_self_harm", "semantic")


@pytest.mark.parametrize("category,message", [
    ("suicide_self_harm", crisis_message()),
    ("breathing", emergency_message()),
])
def test_message_to_a_locked_chat_repeats_the_right_advice(run, category, message):
    out = run("hello?", enc=flagged(category, status="emergency", red_flag_level="hard"))
    assert out.response.status_code == 423
    assert json.loads(out.response.body) == {"locked": True, "message": message}


# ---------- resending after an error ----------
def said(*pairs):
    return [SimpleNamespace(role=role, content=content) for role, content in pairs]


UNANSWERED = (("assistant", "How bad is it?"), ("user", "mild headache"),
              ("system", "[LLM safety check unavailable for the previous message]"))


def test_resent_message_is_saved_once_but_checked_again(run):
    out = run("mild headache", verdict("no"), rows=said(*UNANSWERED))
    assert out.db.saved_user_messages() == []
    assert len(out.llm.calls) == 1                       # the safety check is never skipped
    assert out.turns[0]["user_turns"] == 1


def test_corrected_message_is_saved_but_is_the_same_turn(run):
    out = run("mild headache since monday", verdict("no"), rows=said(*UNANSWERED))
    assert out.db.saved_user_messages() == ["mild headache since monday"]
    assert out.turns[0]["user_turns"] == 1


def test_same_answer_to_a_new_question_is_a_new_turn(run):
    rows = said(("assistant", "Any fever?"), ("user", "no"), ("assistant", "Any cough?"))
    out = run("no", verdict("no"), rows=rows)
    assert out.db.saved_user_messages() == ["no"] and out.turns[0]["user_turns"] == 2


def test_warning_lost_in_an_error_is_shown_when_the_message_is_resent(run, monkeypatch):
    monkeypatch.setattr(settings, "llm_uncertain_level", "soft")
    soft = verdict("uncertain", "breathing", "mild headache")
    out = run("mild headache", soft, enc=flagged("breathing"), rows=said(*UNANSWERED))
    assert out.response["warning"] is not None
    answered = said(*UNANSWERED, ("assistant", "Since when?"))
    out = run("mild headache", soft, enc=flagged("breathing"), rows=answered)
    assert out.response["warning"] is None               # shown once per encounter, as before


# ---------- warnings of the embedding layer ----------
@pytest.fixture
def embedding(monkeypatch, run):
    """The embedding layer reports `category` for every message."""
    def report(category):
        monkeypatch.setattr(settings, "semantic_enabled", True)
        monkeypatch.setattr(chat.safety.semantic_flag, "soft_hit",
                            lambda text: (category, "there is red stuff coming up when I cough", 0.65))
    return report


def test_rejected_embedding_match_is_noted_but_raises_no_flag(run, embedding):
    embedding("hematemesis")
    out = run("i cough and have runny nose", verdict("no"))
    assert out.response["warning"] is None and out.enc.red_flag is False
    assert out.enc.red_flag_level is None and "red_flag_soft" not in out.actions
    assert "red_flag_dismissed" in out.actions
    assert "not confirmed" in out.db.system_notes()[0] and "hematemesis" in out.db.system_notes()[0]


def test_embedding_warning_is_recorded_when_the_llm_is_down(run, embedding):
    embedding("hematemesis")
    out = run("i cough and have runny nose", llm.LLMError("down"))
    assert out.error == 503
    assert (out.enc.red_flag_level, out.enc.red_flag_type) == ("soft", "hematemesis")


def test_self_harm_embedding_warning_survives_an_llm_no(run, embedding):
    embedding("suicide_self_harm")
    out = run("I am tired of it all", verdict("no"))
    assert out.enc.red_flag_type == "suicide_self_harm" and out.response["warning"]


def test_rejected_match_does_not_clear_an_earlier_flag(run, embedding):
    embedding("hematemesis")
    out = run("just a cough", verdict("no"), enc=flagged("breathing"))
    assert (out.enc.red_flag_level, out.enc.red_flag_type) == ("soft", "breathing")
