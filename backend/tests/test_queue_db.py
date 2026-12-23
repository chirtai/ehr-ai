"""The doctor queue against a real PostgreSQL. Run with:  pytest -o addopts="" -m db"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import doctor
from app.db import session
from tests.test_jobs_db import add_encounter, env  # noqa: F401  (env is a fixture)

pytestmark = pytest.mark.db
SOFT = {"red_flag": True, "red_flag_level": "soft", "red_flag_type": "breathing"}


@pytest.fixture
def db(env):  # noqa: F811
    s = session.SessionLocal()
    yield s
    s.close()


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
