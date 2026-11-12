# NOT TESTED by the author: build it, then read the first error if there is one.
FROM apache/airflow:latest
# ^ pin a version once it works, so a new release cannot surprise you

USER root
# pg_dump must be at least as new as the server (16), and Debian's own package is older.
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gnupg lsb-release \
 && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc | gpg --dearmor -o /usr/share/keyrings/pgdg.gpg \
 && echo "deb [signed-by=/usr/share/keyrings/pgdg.gpg] http://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" \
      > /etc/apt/sources.list.d/pgdg.list \
 && apt-get update && apt-get install -y --no-install-recommends postgresql-client-16 \
 && rm -rf /var/lib/apt/lists/*

USER airflow
# The jobs get their own virtualenv: SQLAlchemy 2, torch... can never clash with Airflow's pinned packages
COPY requirements-jobs.txt /tmp/requirements-jobs.txt
RUN python -m venv /home/airflow/jobs-venv \
 && /home/airflow/jobs-venv/bin/pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && /home/airflow/jobs-venv/bin/pip install --no-cache-dir -r /tmp/requirements-jobs.txt
