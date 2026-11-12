import json
from collections import Counter
from datetime import date, timezone

import pytest
from cryptography.fernet import Fernet

from app.config import settings
from jobs import backup, metrics, research, run


@pytest.fixture
def salt(monkeypatch):
    monkeypatch.setattr(settings, "research_salt", "s" * 32)


# ---------- research pseudonyms and k-anonymity ----------
def test_pseudonym_is_stable_keyed_and_hides_the_id(salt, monkeypatch):
    eid = "00000000-0000-0000-0000-000000000042"
    a = research.pseudonym(eid)
    assert a == research.pseudonym(eid) and len(a) == 32 and eid not in a and "42" not in a[:0]
    monkeypatch.setattr(settings, "research_salt", "t" * 32)
    assert research.pseudonym(eid) != a                       # a different salt gives different pseudonyms


def test_pseudonym_needs_a_real_salt(monkeypatch):
    monkeypatch.setattr(settings, "research_salt", "short")
    with pytest.raises(RuntimeError, match="RESEARCH_SALT"):
        research.pseudonym("x")


def test_k_anonymity_guard():
    A, B = (50, "M", "ent", "H66"), (30, "F", "ent", "H66")
    cands = {"p1": A, "p2": A, "p3": A, "p4": B}
    ok, held = research.eligible(cands, Counter(), k=3)
    assert ok == {"p1", "p2", "p3"} and held == 1               # B is alone: held back
    ok, held = research.eligible({"p4": B}, Counter({B: 2}), k=3)
    assert ok == {"p4"} and held == 0                           # earlier exports count towards the group
    ok, held = research.eligible(cands, Counter(), k=1)
    assert len(ok) == 4


# ---------- backups ----------
def test_backup_refuses_without_a_key(monkeypatch):
    monkeypatch.setattr(settings, "backup_key", "")
    with pytest.raises(RuntimeError, match="BACKUP_KEY"):
        backup._fernet()
    monkeypatch.setattr(settings, "backup_key", "not-a-key")
    with pytest.raises(RuntimeError, match="valid"):
        backup._fernet()


def test_compare_counts_accepts_growth_during_the_dump_and_flags_loss():
    t = backup.TABLES
    before, after = {k: 10 for k in t}, {k: 12 for k in t}
    assert backup.compare_counts(before, after, {k: 11 for k in t}) == {}
    bad = backup.compare_counts(before, after, {**{k: 11 for k in t}, "patients": 3})
    assert list(bad) == ["patients"]
    assert "audit_log" in backup.compare_counts(before, after, {k: 10 for k in t if k != "audit_log"})


def test_prune_keeps_the_newest(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path))
    for n in ("20260101_000000", "20260102_000000", "20260103_000000"):
        (tmp_path / f"ehr_{n}.dump.enc").write_bytes(b"x")
        (tmp_path / f"ehr_{n}.dump.enc.json").write_text("{}")
    assert backup.prune(2) == 1
    assert sorted(p.name for p in tmp_path.glob("ehr_*.dump.enc")) == [
        "ehr_20260102_000000.dump.enc", "ehr_20260103_000000.dump.enc"]
    assert not (tmp_path / "ehr_20260101_000000.dump.enc.json").exists()


def test_fernet_roundtrip_and_wrong_key(monkeypatch):
    k1, k2 = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "backup_key", k1)
    blob = backup._fernet().encrypt(b"PGDMP secret")
    assert b"secret" not in blob
    monkeypatch.setattr(settings, "backup_key", k2)
    from cryptography.fernet import InvalidToken
    with pytest.raises(InvalidToken):
        backup._fernet().decrypt(blob)


# ---------- metrics window and the runner ----------
def test_metrics_window_is_one_utc_day():
    a, b = metrics.window(date(2026, 11, 8))
    assert a.tzinfo == timezone.utc and (b - a).days == 1 and a.hour == 0


def test_runner_rejects_unknown_jobs(capsys):
    assert run.main(["nope"]) == 2
    assert "Unknown job" in capsys.readouterr().out


def test_job_order_is_sane():
    assert run.ORDER.index("backup") < run.ORDER.index("verify")
    assert set(run.ORDER) == set(run.JOBS)
    json.dumps(run.ORDER)


def test_decrypt_file_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "backup_key", Fernet.generate_key().decode())
    src, dst = tmp_path / "b.dump.enc", tmp_path / "out.dump"
    src.write_bytes(backup._fernet().encrypt(b"PGDMP-pretend-archive"))
    assert backup.decrypt_file(src, dst) == len(b"PGDMP-pretend-archive")
    assert dst.read_bytes() == b"PGDMP-pretend-archive"
    monkeypatch.setattr(settings, "backup_key", Fernet.generate_key().decode())
    with pytest.raises(RuntimeError, match="wrong BACKUP_KEY"):
        backup.decrypt_file(src, tmp_path / "x.dump")
    assert not (tmp_path / "x.dump").exists()                      # nothing is written on failure
