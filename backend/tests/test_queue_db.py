"""The doctor queue against a real PostgreSQL. Run with:  pytest -o addopts="" -m db"""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import doctor
from app.config import settings
from app.db import session
from tests.test_jobs_db import NOW, add_encounter, env  # noqa: F401  (env is a fixture)

pytestmark = pytest.mark.db
SOFT = {"red_flag": True, "red_flag_level": "soft", "red_flag_type": "breathing"}


@pytest.fixture
def db(env):  # noqa: F811
    s = session.SessionLocal()
    yield s
    s.close()


def queue_order(db):
    return [i["id"] for i in doctor.queue(specialty=None, user=None, db=db)]


def queue_ids(db, specialty=None):
    return {i["id"] for i in doctor.queue(specialty=specialty, user=None, db=db)}


def test_queue_shows_an_unfinished_intake_only_when_it_is_flagged(db):
    flagged = add_encounter(db, "intake", **SOFT)
    add_encounter(db, "intake")
    add_encounter(db, "abandoned", **SOFT)
    waiting = add_encounter(db, "waiting")
    assert queue_ids(db) == {str(flagged.id), str(waiting.id)}


def test_specialty_filter_never_hides_a_case_without_a_specialty(db):
    flagged = add_encounter(db, "intake", **SOFT)
    ent = add_encounter(db, "waiting", specialty="ent")
    add_encounter(db, "waiting", specialty="cardiology")
    assert queue_ids(db, "ent") == {str(flagged.id), str(ent.id)}


def test_flagged_intake_cannot_be_claimed_while_the_patient_is_chatting(db):
    flagged = add_encounter(db, "intake", **SOFT)
    with pytest.raises(HTTPException) as e:
        doctor.claim(flagged.id, request=None, user=SimpleNamespace(id=None), db=db)
    assert e.value.status_code == 409


def test_urgent_case_survives_the_limit(db, monkeypatch):
    monkeypatch.setattr(doctor, "QUEUE_LIMIT", 3, raising=False)
    for _ in range(4):
        add_encounter(db, "waiting", triage_score=10)
    urgent = add_encounter(db, "emergency", triage_score=100)
    order = queue_order(db)
    assert len(order) == 3 and order[0] == str(urgent.id)


def test_waiting_time_counts_before_the_limit(db, monkeypatch):
    monkeypatch.setattr(doctor, "QUEUE_LIMIT", 2, raising=False)
    monkeypatch.setattr(settings, "queue_aging_per_10min", 5)
    monkeypatch.setattr(settings, "queue_aging_cap", 20)
    new = add_encounter(db, "waiting", triage_score=45)
    add_encounter(db, "waiting", triage_score=30, created=NOW - timedelta(minutes=25))      # 30 + 10
    capped = add_encounter(db, "waiting", triage_score=30, created=NOW - timedelta(hours=9))  # 30 + 20
    items = doctor.queue(specialty=None, user=None, db=db)
    assert [(i["id"], i["priority"]) for i in items] == [(str(capped.id), 50), (str(new.id), 45)]


def test_equal_priority_is_served_in_order_of_arrival(db):
    late = add_encounter(db, "waiting", triage_score=40)
    early = add_encounter(db, "waiting", triage_score=40, created=NOW - timedelta(hours=1))
    assert queue_order(db) == [str(early.id), str(late.id)]


@pytest.mark.parametrize("status", ["intake", "waiting"])
def test_unscored_self_harm_warning_is_urgent(db, status):
    semi_urgent = add_encounter(db, "waiting", triage_score=55)
    breathing = add_encounter(db, "intake", **SOFT)                      # unscored: counts as 50
    self_harm = add_encounter(db, status, **{**SOFT, "red_flag_type": "suicide_self_harm"})
    assert queue_order(db) == [str(self_harm.id), str(semi_urgent.id), str(breathing.id)]


def test_a_stored_score_is_not_replaced_for_self_harm(db):
    e = add_encounter(db, "emergency", triage_score=100, red_flag=True, red_flag_level="hard",
                      red_flag_type="suicide_self_harm")
    assert [(i["id"], i["priority"]) for i in doctor.queue(specialty=None, user=None, db=db)] == [(str(e.id), 100)]
