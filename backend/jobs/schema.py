"""DDL for the nightly jobs. The Alembic migration uses exactly these statements (copy them
into it); the tests apply them to a scratch database."""

UPGRADE = [
    "CREATE SCHEMA IF NOT EXISTS ops",
    "CREATE SCHEMA IF NOT EXISTS research",
    """CREATE TABLE IF NOT EXISTS ops.job_runs (
        id          bigserial PRIMARY KEY,
        job         text NOT NULL,
        started_at  timestamptz NOT NULL DEFAULT now(),
        finished_at timestamptz,
        status      text NOT NULL DEFAULT 'running'
                    CHECK (status IN ('running', 'ok', 'failed')),
        summary     jsonb)""",
    "CREATE INDEX IF NOT EXISTS ix_job_runs_job_started ON ops.job_runs (job, started_at DESC)",
    """CREATE TABLE IF NOT EXISTS ops.daily_metrics (
        day         date PRIMARY KEY,
        data        jsonb NOT NULL,
        computed_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE IF NOT EXISTS research.cases (
        pid          text PRIMARY KEY,
        year_month   text NOT NULL,
        age_band     integer,
        sex          text,
        specialty    text,
        primary_cat  text NOT NULL DEFAULT 'none',
        icd10_cats   text[] NOT NULL DEFAULT '{}',
        drugs        text[] NOT NULL DEFAULT '{}',
        text_anon    text NOT NULL,
        exported_at  timestamptz NOT NULL DEFAULT now())""",
    "CREATE INDEX IF NOT EXISTS ix_research_qi ON research.cases (age_band, sex, specialty, primary_cat)",
    "ALTER TABLE encounters DROP CONSTRAINT IF EXISTS ck_encounters_status",
    """ALTER TABLE encounters ADD CONSTRAINT ck_encounters_status CHECK (
        status IN ('intake', 'emergency', 'waiting', 'in_exam', 'done', 'abandoned'))""",
]

DOWNGRADE = [
    "UPDATE encounters SET status = 'intake' WHERE status = 'abandoned'",
    "ALTER TABLE encounters DROP CONSTRAINT IF EXISTS ck_encounters_status",
    """ALTER TABLE encounters ADD CONSTRAINT ck_encounters_status CHECK (
        status IN ('intake', 'emergency', 'waiting', 'in_exam', 'done'))""",
    "DROP SCHEMA IF EXISTS research CASCADE",
    "DROP SCHEMA IF EXISTS ops CASCADE",
]
