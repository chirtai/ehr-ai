import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import create_engine, text

from app.config import settings
from app.db import session

BACKEND_DIR = Path(__file__).resolve().parents[1]
COMPOSE_FILE = BACKEND_DIR.parent / "docker-compose.yml"
TABLES = ("users", "patients", "allergies", "medical_history", "encounters", "chat_messages",
          "extracted_data", "soap_notes", "orders", "prescriptions", "encounter_diagnoses", "audit_log")


def backup_dir() -> Path:
    return (BACKEND_DIR / settings.backup_dir).resolve()      # absolute paths in .env also work


def _fernet() -> Fernet:
    if not settings.backup_key:
        raise RuntimeError("BACKUP_KEY is not set: refusing to write an unencrypted backup")
    try:
        return Fernet(settings.backup_key.encode())
    except ValueError as e:
        raise RuntimeError("BACKUP_KEY is not a valid Fernet key") from e


def _conn_flags(db: str) -> list[str]:
    flags = ["-U", settings.postgres_user, "-d", db]
    if settings.backup_mode == "local":
        flags = ["-h", settings.postgres_host, "-p", str(settings.postgres_port), *flags]
    return flags


def _run(args: list[str], data: bytes | None = None) -> bytes:
    """Run a PostgreSQL client tool: inside the docker container, or locally (BACKUP_MODE)."""
    if settings.backup_mode == "docker":
        cmd, env = ["docker", "compose", "-f", str(COMPOSE_FILE), "exec", "-T", "postgres", *args], None
    else:
        cmd, env = args, {**os.environ, "PGPASSWORD": settings.postgres_password}
    r = subprocess.run(cmd, input=data, capture_output=True, env=env, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {r.stderr.decode(errors='replace')[:400]}")
    return r.stdout


def table_counts(engine) -> dict[str, int]:
    with engine.connect() as c:
        return {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in TABLES}   # names are constants


def _manifest_path(p: Path) -> Path:
    return Path(str(p) + ".json")


def _backups() -> list[Path]:
    return sorted(backup_dir().glob("ehr_*.dump.enc"))


def run_backup() -> dict:
    """pg_dump (custom format) -> encrypt -> write atomically -> manifest -> prune old files.
    The terminology schema is excluded: it is reloaded from the original licensed files."""
    d = backup_dir()
    d.mkdir(parents=True, exist_ok=True)
    fernet = _fernet()                                   # fail before dumping anything
    before = table_counts(session.engine)
    raw = _run(["pg_dump", *_conn_flags(settings.postgres_db), "-Fc", "--exclude-schema=terminology"])
    after = table_counts(session.engine)
    if not raw.startswith(b"PGDMP"):
        raise RuntimeError("pg_dump did not produce a custom-format archive")
    enc = fernet.encrypt(raw)
    path = d / f"ehr_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.dump.enc"
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(enc)
    tmp.replace(path)                                    # a half-written file never has the final name
    _manifest_path(path).write_text(json.dumps({
        "file": path.name, "created_at": datetime.now(timezone.utc).isoformat(),
        "db": settings.postgres_db, "bytes_plain": len(raw), "bytes_encrypted": len(enc),
        "sha256": hashlib.sha256(enc).hexdigest(), "counts_before": before, "counts_after": after,
    }, indent=1))
    removed = prune(settings.backup_keep)
    return {"file": path.name, "bytes": len(enc), "rows": sum(after.values()), "pruned": removed}


def prune(keep: int) -> int:
    files = _backups()
    old = files[:-keep] if keep > 0 else []
    for p in old:
        p.unlink(missing_ok=True)
        _manifest_path(p).unlink(missing_ok=True)
    return len(old)


def compare_counts(before: dict, after: dict, restored: dict) -> dict:
    """The dump was taken between the two counts, so each restored count must lie between them."""
    bad = {}
    for t in TABLES:
        lo, hi = sorted((before[t], after[t]))
        if not lo <= restored.get(t, -1) <= hi:
            bad[t] = {"expected_between": [lo, hi], "restored": restored.get(t)}
    return bad


def verify_backup(path: Path | None = None) -> dict:
    """Restore the newest backup into a scratch database and compare row counts. A backup that
    was never restored is a hope, not a backup."""
    path = path or (_backups() or [None])[-1]
    if path is None:
        raise RuntimeError("No backup found to verify")
    manifest = json.loads(_manifest_path(path).read_text())
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != manifest["sha256"]:
        raise RuntimeError("Backup file does not match its manifest (corrupted?)")
    try:
        raw = _fernet().decrypt(blob)
    except InvalidToken as e:
        raise RuntimeError("Cannot decrypt the backup: wrong BACKUP_KEY or corrupted file") from e

    scratch = f"{settings.postgres_db}_restore_check"
    base = settings.database_url.rsplit("/", 1)[0]
    admin = create_engine(base + "/postgres", isolation_level="AUTOCOMMIT")
    scratch_engine = None
    try:
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{scratch}" WITH (FORCE)'))
            c.execute(text(f'CREATE DATABASE "{scratch}"'))
        _run(["pg_restore", *_conn_flags(scratch), "--no-owner"], data=raw)
        scratch_engine = create_engine(f"{base}/{scratch}")
        restored = table_counts(scratch_engine)
    finally:
        if scratch_engine is not None:
            scratch_engine.dispose()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{scratch}" WITH (FORCE)'))
        admin.dispose()
    bad = compare_counts(manifest["counts_before"], manifest["counts_after"], restored)
    if bad:
        raise RuntimeError(f"Restored row counts do not match: {bad}")
    return {"file": path.name, "tables_checked": len(TABLES), "rows": sum(restored.values())}


def verify_latest() -> dict:
    return verify_backup(None)


def decrypt_file(src: Path, dst: Path) -> int:
    """Disaster recovery: write the plain pg_dump archive. The output is UNENCRYPTED patient data:
    restore it, then delete it."""
    try:
        raw = _fernet().decrypt(src.read_bytes())
    except InvalidToken as e:
        raise RuntimeError("Cannot decrypt the backup: wrong BACKUP_KEY or corrupted file") from e
    dst.write_bytes(raw)
    return len(raw)
