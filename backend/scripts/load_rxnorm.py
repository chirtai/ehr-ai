"""Load RxNorm into terminology.* (replaces the old `rxnorm` command of load_terminology.py).

    python -m scripts.load_rxnorm data/terminology/rxnorm/prescribe/rrf     # current prescribable drugs (recommended)
    python -m scripts.load_rxnorm data/terminology/rxnorm/rrf               # the full release

The folder must be the one that holds RXNCONSO.RRF and RXNREL.RRF. If you give the unzipped release
root, the folder rrf/ (the FULL set) is used. Reloading replaces the previous RxNorm data."""
import csv
import io
import sys
from pathlib import Path

from app.db import session
from app.services.terminology import norm_term

SEARCH_TTY = {"IN", "PIN", "MIN", "BN", "SCD", "SBD"}   # shown in the drug picker: they get search terms
WALK_TTY = {"SCDC", "SBDC"}                             # only used to walk from a drug to its ingredients
# Relations are stored as  subject --rel--> object  (RXNREL: RXCUI2 has RELA to RXCUI1), e.g.
#   SCD consists_of SCDC,  SCDC has_ingredient IN,  BN tradename_of IN,  SBD tradename_of SCD ...
KEEP_RELA = {"consists_of", "has_ingredient", "has_ingredients", "has_precise_ingredient",
             "tradename_of", "form_of", "has_part"}
BATCH = 200_000
COLS = {"concept": ("system", "code", "display", "tag"),
        "term": ("system", "code", "term", "norm", "kind"),
        "relation": ("system", "source_code", "rel", "target_code")}


class Sink:
    """Buffers rows and bulk-loads them with COPY."""

    def __init__(self, cur):
        self.cur, self.buf, self.n = cur, {k: [] for k in COLS}, {k: 0 for k in COLS}

    def add(self, table, row):
        self.buf[table].append(row)
        if len(self.buf[table]) >= BATCH:
            self.flush(table)

    def flush(self, table=None):
        for t in ([table] if table else list(COLS)):
            if self.buf[t]:
                b = io.StringIO()
                csv.writer(b).writerows(self.buf[t])
                b.seek(0)
                self.cur.copy_expert(f"COPY terminology.{t} ({','.join(COLS[t])}) FROM STDIN WITH (FORMAT csv)", b)
                self.n[t] += len(self.buf[t])
                self.buf[t] = []


def find_folder(folder: str) -> Path:
    p = Path(folder)
    for cand in (p, p / "rrf"):
        if (cand / "RXNCONSO.RRF").is_file() and (cand / "RXNREL.RRF").is_file():
            return cand
    raise SystemExit(f"RXNCONSO.RRF and RXNREL.RRF not found in {p} (or in {p / 'rrf'}). "
                     "Point to the folder that holds them, e.g. .../prescribe/rrf")


def load(cur, folder: str) -> dict:
    src = find_folder(folder)
    print("RxNorm source:", src)
    for t in ("relation", "term", "concept"):
        cur.execute(f"DELETE FROM terminology.{t} WHERE system = 'RXNORM'")
    sink = Sink(cur)

    # RXNCONSO columns: 0 RXCUI, 1 LAT, 11 SAB, 12 TTY, 14 STR, 16 SUPPRESS
    tty, name, atoms, synonyms = {}, {}, [], []
    with (src / "RXNCONSO.RRF").open(encoding="utf-8") as f:
        for line in f:
            p = line.split("|")
            if len(p) < 17 or p[11] != "RXNORM" or p[1] != "ENG" or p[16] != "N":    # blank or short line: skip
                continue
            if p[12] in SEARCH_TTY | WALK_TTY:
                tty.setdefault(p[0], p[12])
                name.setdefault(p[0], p[14])
                if p[12] in SEARCH_TTY:
                    atoms.append((p[0], p[12], p[14]))
            elif p[12] == "SY":
                synonyms.append((p[0], p[14]))

    for rxcui, t in tty.items():
        sink.add("concept", ("RXNORM", rxcui, name[rxcui], t))
    seen = set()
    for rxcui, kind, text in atoms + [(r, "SY", s) for r, s in synonyms if tty.get(r) in SEARCH_TTY]:
        n = norm_term(text)
        if n and (rxcui, n) not in seen:
            seen.add((rxcui, n))
            sink.add("term", ("RXNORM", rxcui, text, n, kind))

    # RXNREL columns: 0 RXCUI1 (object), 3 REL, 4 RXCUI2 (subject), 7 RELA, 10 SAB
    edges = set()
    with (src / "RXNREL.RRF").open(encoding="utf-8") as f:
        for line in f:
            p = line.split("|")
            if len(p) > 10 and p[10] == "RXNORM" and p[7] in KEEP_RELA and p[0] in tty and p[4] in tty:
                edges.add((p[4], p[7], p[0]))
    for s, rela, o in edges:
        sink.add("relation", ("RXNORM", s, rela, o))
    sink.flush()
    if not tty:
        raise RuntimeError("0 RxNorm concepts were loaded: wrong folder or format. Nothing was changed.")
    for t in ("concept", "term", "relation"):
        cur.execute(f"ANALYZE terminology.{t}")
    return {"concepts": sink.n["concept"], "terms": sink.n["term"], "relations": sink.n["relation"]}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    raw = session.engine.raw_connection()
    try:
        counts = load(raw.cursor(), argv[0])
        raw.commit()                       # one transaction: any error leaves the old data untouched
        print("RXNORM loaded:", counts)
        return 0
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
