import uuid

import pytest

from app.db import models as m
from app.db import seed


class FakeSession:
    """Keeps added rows in memory. Only answers User lookups by email."""

    def __init__(self, emails=()):
        self.emails, self.added = set(emails), []

    def query(self, model):
        assert model is m.User
        return self

    def filter_by(self, email):
        self.wanted = email
        return self

    def first(self):
        return self.wanted if self.wanted in self.emails else None

    def add(self, row):
        self.added.append(row)

    def add_all(self, rows):
        self.added += rows

    def flush(self):
        for row in self.added:
            if isinstance(row, m.Patient) and row.id is None:
                row.id = uuid.uuid4()

    def commit(self):
        pass

    def close(self):
        pass

    def of(self, model):
        return [r for r in self.added if isinstance(r, model)]


@pytest.fixture
def run(monkeypatch):
    def start(*emails):
        db = FakeSession(emails)
        monkeypatch.setattr(seed, "SessionLocal", lambda: db)
        seed.seed()
        return db
    return start


def test_empty_database_gets_every_demo_account(run):
    db = run()
    users = {u.email: u for u in db.of(m.User)}
    assert set(users) == {"doctor@demo1.vn", "patient@demo.vn", "patient2@demo.vn"}
    first, second = users["patient@demo.vn"].patient_id, users["patient2@demo.vn"].patient_id
    assert first and second and first != second
    # Every chart entry belongs to the first patient: the second one has an empty chart
    chart = db.of(m.Allergy) + db.of(m.MedicalHistory)
    assert len(chart) == 3 and {row.patient_id for row in chart} == {first}


def test_older_database_only_gets_the_second_patient(run):
    db = run("doctor@demo1.vn", "patient@demo.vn")
    assert [u.email for u in db.of(m.User)] == ["patient2@demo.vn"]
    assert len(db.of(m.Patient)) == 1 and not db.of(m.Allergy) + db.of(m.MedicalHistory)


def test_complete_database_is_left_alone(run):
    assert run("doctor@demo1.vn", "patient@demo.vn", "patient2@demo.vn").added == []
