"""Integration tests against a REAL PostgreSQL (a scratch database is created and dropped).
Run with:  pytest -m db      (they are skipped by default)"""
import re
import shutil
from datetime import date, datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.crypto import encrypt_text
from app.db import models as m
from app.db import session
from jobs import backup, common, housekeeping, metrics, research, run, schema

pytestmark = pytest.mark.db
TEST_DB = "ehr_jobs_test"
NOW = datetime.now(timezone.utc)


@pytest.fixture
def env(monkeypatch, tmp_path):
    base = settings.database_url.rsplit("/", 1)[0]
    admin = create_engine(base + "/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {TEST_DB}"))
    monkeypatch.setattr(settings, "postgres_db", TEST_DB)
    eng = create_engine(settings.database_url)
    session.Base.metadata.create_all(eng)
    with eng.begin() as c:
        for stmt in schema.UPGRADE:
            c.execute(text(stmt))
    monkeypatch.setattr(session, "engine", eng)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(bind=eng, autoflush=False))
    monkeypatch.setattr(settings, "backup_mode", "local")
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(settings, "backup_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "research_salt", "x" * 32)
    monkeypatch.setattr(settings, "research_k", 3)
    yield eng
    eng.dispose()
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
    admin.dispose()


def add_encounter(db, status, created=None, msg_at=None, **fields):
    p = m.Patient(full_name_enc=encrypt_text("Test Person"), dob=date(1980, 1, 1), sex="M")
    db.add(p)
    db.flush()
    e = m.Encounter(patient_id=p.id, status=status, created_at=created or NOW, updated_at=created or NOW,
                    **fields)
    db.add(e)
    db.flush()
    if msg_at:
        db.add(m.ChatMessage(encounter_id=e.id, role="user", content="hi", created_at=msg_at))
    db.commit()
    return e


def add_signed(db, name, age, sex, spec="ent", code="H66.9", drug="amoxicillin 500 mg", days_ago=1):
    first = name.split()[-1]
    p = m.Patient(full_name_enc=encrypt_text(name), sex=sex, dob=date.today() - timedelta(days=age * 365 + 100))
    db.add(p)
    db.flush()
    e = m.Encounter(patient_id=p.id, status="done", specialty=spec, screening_done=True)
    db.add(e)
    db.flush()
    final = {"S": f"Reason for visit (patient's words): \"my name is {first}\"\n"
                  f"Reported symptoms: ear pain. Per chart: {age}-year-old.",
             "O": "Temp 37 C", "A": "Otitis media", "P": f"Advise {first} to return on 15/01/2026."}
    db.add(m.SoapNote(encounter_id=e.id, ai_draft={}, final_version=final,
                      verified_at=NOW - timedelta(days=days_ago)))
    db.add(m.EncounterDiagnosis(encounter_id=e.id, code=code, display="Dx"))
    db.add(m.Prescription(encounter_id=e.id, drug=drug))
    db.commit()
    return e


# ---------- schema ----------
def test_migration_widens_the_status_check_and_can_be_reverted(env):
    with env.begin() as c:
        for stmt in schema.DOWNGRADE:
            c.execute(text(stmt))
    db = session.SessionLocal()
    with pytest.raises(IntegrityError):
        add_encounter(db, "abandoned")                          # rejected by the old constraint
    db.rollback()
    with env.begin() as c:
        for stmt in schema.UPGRADE:
            c.execute(text(stmt))
    add_encounter(db, "abandoned")                              # accepted after the migration
    db.close()


# ---------- housekeeping ----------
def test_housekeeping_abandons_only_stale_intakes(env):
    db = session.SessionLocal()
    old = NOW - timedelta(hours=10)
    stale = add_encounter(db, "intake", created=old)
    chatting = add_encounter(db, "intake", created=old, msg_at=NOW - timedelta(minutes=5))
    fresh = add_encounter(db, "intake")
    waiting = add_encounter(db, "waiting", created=old)
    stuck = add_encounter(db, "in_exam", created=NOW - timedelta(hours=15))
    out = housekeeping.run()
    assert out["abandoned"] == 1 and out["stuck_in_exam_over_12h"] == 1
    status = {str(e.id): s for e, s in [(stale, "abandoned"), (chatting, "intake"), (fresh, "intake"),
                                         (waiting, "waiting"), (stuck, "in_exam")]}
    with env.connect() as c:
        got = {str(r.id): r.status for r in c.execute(text("SELECT id, status FROM encounters"))}
        audit = c.execute(text("SELECT resource FROM audit_log WHERE action='abandon_intake'")).scalars().all()
    assert got == status and audit == [f"encounter:{stale.id}"]
    assert housekeeping.run()["abandoned"] == 0                 # idempotent
    db.close()


def test_housekeeping_hands_a_stale_flagged_intake_to_a_doctor(env):
    db = session.SessionLocal()
    old = NOW - timedelta(hours=10)
    soft = {"red_flag": True, "red_flag_level": "soft", "red_flag_type": "suicide_self_harm"}
    flagged = add_encounter(db, "intake", created=old, **soft)
    chatting = add_encounter(db, "intake", created=old, msg_at=NOW - timedelta(minutes=5), **soft)
    plain = add_encounter(db, "intake", created=old)
    out = housekeeping.run()
    assert out["abandoned"] == 1 and out["flagged_sent_to_queue"] == 1
    with env.connect() as c:
        got = {r.id: r.status for r in c.execute(text("SELECT id, status FROM encounters"))}
        audit = {(r.action, r.resource) for r in c.execute(text("SELECT action, resource FROM audit_log"))}
    assert got == {flagged.id: "waiting", chatting.id: "intake", plain.id: "abandoned"}
    assert audit == {("escalate_intake", f"encounter:{flagged.id}"), ("abandon_intake", f"encounter:{plain.id}")}
    assert housekeeping.run()["flagged_sent_to_queue"] == 0     # idempotent
    db.close()


# ---------- research export ----------
def test_research_export_is_k_anonymous_and_leaks_nothing(env):
    db = session.SessionLocal()
    group = [add_signed(db, f"Nguyễn Văn {n}", 52, "M") for n in ("Bình", "Dũng", "Hải", "Khoa")]
    lonely = add_signed(db, "Trần Thị Lan", 29, "F", spec="cardiology", code="R07.4", drug="aspirin")
    out = research.run_export()
    assert out == {"k": 3, "pending": 5, "exported": 4, "held_back_for_k": 1, "skipped_unreadable": 0}

    with env.connect() as c:
        rows = c.execute(text("SELECT * FROM research.cases")).mappings().all()
    ids = {str(e.id) for e in group + [lonely]}
    blob = " ".join(str(v) for r in rows for v in r.values()).lower()
    assert len(rows) == 4 and not ids & {r["pid"] for r in rows}
    for word in ("binh", "bình", "dung", "dũng", "hai", "khoa", "nguyen", "nguyễn", "tran", "lan"):
        assert not re.search(rf"\b{re.escape(word)}\b", blob), word       # whole words: "plan" is fine
    for banned in ("my name is", "reason for visit", "15/01/2026", "52-year-old", *ids):
        assert banned.lower() not in blob, banned
    assert "[date]" in blob and "50-54 years old" in blob
    r = rows[0]
    assert (r["age_band"], r["sex"], r["specialty"], r["primary_cat"]) == (50, "M", "ent", "H66")
    assert "amoxicillin" in r["drugs"] and "penicillin" in r["drugs"]
    assert r["year_month"] == (NOW - timedelta(days=1)).strftime("%Y-%m")

    assert research.run_export()["exported"] == 0               # idempotent: nothing new, lonely still waits
    add_signed(db, "Lê Thị Mai", 28, "F", spec="cardiology", code="R07.4", drug="aspirin")
    add_signed(db, "Phạm Văn Nam", 27, "F", spec="cardiology", code="R07.4", drug="aspirin")
    out = research.run_export()
    assert out["exported"] == 3 and out["held_back_for_k"] == 0  # the held-back case is released when its group grows
    db.close()


def test_research_skips_notes_whose_name_cannot_be_read(env, monkeypatch):
    db = session.SessionLocal()
    add_signed(db, "Nguyen Binh", 52, "M")
    monkeypatch.setattr("app.crypto.decrypt_text", lambda token: (_ for _ in ()).throw(ValueError("bad key")))
    out = research.run_export()
    assert out["exported"] == 0 and out["skipped_unreadable"] == 1
    db.close()


# ---------- metrics ----------
def test_metrics_counts_one_day_and_is_idempotent(env):
    db = session.SessionLocal()
    yesterday = NOW - timedelta(days=1)
    e = add_encounter(db, "emergency", created=yesterday)
    db.query(m.Encounter).filter_by(id=e.id).update(
        {"red_flag": True, "red_flag_level": "hard", "red_flag_source": "regex"})
    add_encounter(db, "waiting", created=NOW - timedelta(days=3))        # another day: not counted
    s = add_signed(db, "A B Cuong", 40, "M", days_ago=1)
    db.query(m.SoapNote).filter_by(encounter_id=s.id).update({"final_version": {
        "S": "s", "O": "o", "A": "a", "P": "p", "meta": {"edit_stats": {"overall": 0.8}}}})
    for action in ("allergy_override", "allergy_override", "llm_safety_error", "layer_error:semantic", "login"):
        db.add(m.AuditLog(action=action, resource="x", at=yesterday))
    db.commit()
    day = yesterday.date()
    out = metrics.run(day)
    assert out["notes_signed"] == 1 and out["red_flags"] == {"hard/regex": 1}
    assert out["audit"] == {"allergy_override": 2, "llm_safety_error": 1, "layer_error:semantic": 1}
    assert out["ai_draft_similarity_avg"] == 0.8
    assert out["encounters_created"] == 1                                # only the emergency one was created yesterday
    metrics.run(day)
    with env.connect() as c:
        assert c.execute(text("SELECT count(*) FROM ops.daily_metrics")).scalar() == 1
    db.close()


# ---------- backup and restore ----------
@pytest.mark.skipif(not shutil.which("pg_dump") or not shutil.which("pg_restore"),
                    reason="pg_dump / pg_restore are not on PATH")
def test_backup_is_encrypted_and_restores(env, tmp_path):
    db = session.SessionLocal()
    add_signed(db, "Nguyen Secretname", 52, "M")
    out = backup.run_backup()
    path = backup.backup_dir() / out["file"]
    blob = path.read_bytes()
    assert b"PGDMP" not in blob and b"Secretname" not in blob and b"ear pain" not in blob
    assert (backup.backup_dir() / (out["file"] + ".json")).exists()

    res = backup.verify_backup()
    assert res["tables_checked"] == len(backup.TABLES) and res["rows"] >= 5
    with env.connect() as c:                                             # the scratch database was dropped
        assert c.execute(text("SELECT count(*) FROM pg_database WHERE datname LIKE '%restore_check'")).scalar() == 0

    path.write_bytes(blob[:-5] + b"XXXXX")                               # corruption is detected
    with pytest.raises(RuntimeError, match="manifest"):
        backup.verify_backup()
    db.close()


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="pg_dump is not on PATH")
def test_verify_fails_with_the_wrong_key(env, monkeypatch):
    backup.run_backup()
    monkeypatch.setattr(settings, "backup_key", Fernet.generate_key().decode())
    with pytest.raises(RuntimeError, match="wrong BACKUP_KEY"):
        backup.verify_backup()


# ---------- the runner ----------
def test_runner_records_every_job_and_isolates_failures(env, monkeypatch, capsys):
    def boom():
        raise ValueError("first line of the problem\nsecond line with patient data")
    monkeypatch.setattr(run, "JOBS", {"housekeeping": housekeeping.run, "backup": boom, "metrics": lambda: {"x": 1}})
    assert run.main(["housekeeping", "backup", "metrics"]) == 1          # one failure -> non-zero exit
    assert "FAILED backup" in capsys.readouterr().out
    with env.connect() as c:
        rows = {r.job: r for r in c.execute(text("SELECT job, status, summary, finished_at FROM ops.job_runs"))}
    assert rows["housekeeping"].status == "ok" and rows["metrics"].status == "ok"   # later jobs still ran
    assert rows["backup"].status == "failed" and rows["backup"].finished_at is not None
    assert "patient data" not in str(rows["backup"].summary)             # only the first line is kept


def test_runner_explains_a_missing_schema(env, capsys):
    with env.begin() as c:
        c.execute(text("DROP SCHEMA ops CASCADE"))
    assert common.schema_ready() is False
    assert run.main(["metrics"]) == 2 and "alembic upgrade head" in capsys.readouterr().out
