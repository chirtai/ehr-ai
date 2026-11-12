import logging
import sys

from jobs import backup, common, housekeeping, metrics, research


def _reindex() -> dict:
    from scripts import reindex            # imported late: it loads the embedding stack
    failed = reindex.run()
    if failed:
        raise RuntimeError(f"{failed} signed note(s) could not be indexed")
    return {"failed": 0}


JOBS = {"housekeeping": housekeeping.run, "backup": backup.run_backup, "verify": backup.verify_latest,
        "reindex": _reindex, "research": research.run_export, "metrics": metrics.run}
ORDER = ["housekeeping", "backup", "verify", "reindex", "research", "metrics"]


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    names = ORDER if not argv or argv == ["all"] else argv
    unknown = [n for n in names if n not in JOBS]
    if unknown:
        print(f"Unknown job(s): {unknown}. Available: {ORDER} or 'all'")
        return 2
    if not common.schema_ready():
        print("The ops/research schema is missing: run  alembic upgrade head  first")
        return 2
    results = {n: common.run_job(n, JOBS[n]) for n in names}         # a failure does not stop the others
    print("\n".join(f"{'OK    ' if ok else 'FAILED'} {n}" for n, ok in results.items()))
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
