"""Nightly jobs for the EHR demo. Each task runs ONE job from backend/jobs (python -m jobs.run <name>),
inside a private virtualenv, so Airflow's own pinned libraries never clash with ours.

Order: housekeeping -> backup -> verify (restore test) -> reindex -> research -> metrics.
verify needs a successful backup; the rest run even if an earlier job failed (trigger_rule=all_done),
because one broken job must not stop the others."""
from datetime import datetime, timedelta

try:                                                   # Airflow 3.x
    from airflow.providers.standard.operators.bash import BashOperator
    from airflow.sdk import DAG
except ImportError:                                    # Airflow 2.x
    from airflow import DAG
    from airflow.operators.bash import BashOperator

RUN = "cd /opt/backend && /home/airflow/jobs-venv/bin/python -m jobs.run"
ORDER = ["housekeeping", "backup", "verify", "reindex", "research", "metrics"]

with DAG(
    dag_id="nightly_ehr",
    description="Backup + restore test, search index catch-up, research export, housekeeping, metrics",
    start_date=datetime(2026, 11, 1),
    schedule="0 2 * * *",              # 02:00 UTC every day
    catchup=False,                     # never replay missed nights: the jobs always work on "now"
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=10)},
    tags=["ehr"],
) as dag:
    tasks = {
        name: BashOperator(task_id=name, bash_command=f"{RUN} {name}",
                           trigger_rule="all_success" if name == "verify" else "all_done")
        for name in ORDER
    }
    for first, second in zip(ORDER, ORDER[1:]):
        tasks[first] >> tasks[second]
