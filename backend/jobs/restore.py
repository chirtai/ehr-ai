"""Disaster recovery helper.

    python -m jobs.restore ../backups/ehr_20261108_020000.dump.enc  recovered.dump

then restore the plain archive into a NEW database (never over a live one without thinking):

    docker compose exec -T postgres createdb -U ehr ehr_recovered
    cmd /c "docker compose exec -T postgres pg_restore -U ehr -d ehr_recovered --no-owner < recovered.dump"

and delete recovered.dump afterwards. Patient names stay unreadable without the original ENCRYPTION_KEY."""
import sys
from pathlib import Path

from jobs import backup


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    n = backup.decrypt_file(Path(argv[0]), Path(argv[1]))
    print(f"wrote {n} bytes to {argv[1]}: this file is NOT encrypted, delete it after the restore")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
