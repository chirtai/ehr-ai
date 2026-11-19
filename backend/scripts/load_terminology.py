import csv
import io
import re
import sys
from pathlib import Path

from app.db.session import engine
from app.services.terminology import _TAG, norm_term
from app.services.icd_claml import expand, parse_claml
from app.services.chv import parse_chv, read_stop_cuis, read_incorrect_pairs

BATCH = 200_000


class Sink:
    """Buffers rows and bulk-loads them with COPY."""
    COLS = {"concept": ("system", "code", "display", "tag"),
            "term": ("system", "code", "term", "norm", "kind"),
            "relation": ("system", "source_code", "rel", "target_code")}

    def __init__(self, conn):
        self.conn, self.buf = conn, {k: [] for k in self.COLS}

    def add(self, table, row):
        self.buf[table].append(row)
        if len(self.buf[table]) >= BATCH:
            self.flush(table)

    def flush(self, table=None):
        for t in ([table] if table else list(self.COLS)):
            rows = self.buf[t]
            if rows:
                b = io.StringIO()
                csv.writer(b).writerows(rows)
                b.seek(0)
                self.conn.cursor().copy_expert(
                    f"COPY terminology.{t} ({','.join(self.COLS[t])}) "
                    "FROM STDIN WITH (FORMAT csv)", b)
                self.buf[t] = []


# ---------------- ICD-10 ----------------
def load_icd_claml(sink, xml_path, system="ICD10"):
    classes, modifiers, mod_classes = parse_claml(xml_path)
    allc = {**classes, **expand(classes, modifiers, mod_classes)}
    for c in allc.values():
        if c["kind"] != "category" or not c["display"]:
            continue
        # tag = "leaf" when nothing is below it: only leaves should be selectable as a diagnosis
        tag = "group" if c["has_sub"] else "leaf"
        sink.add("concept", (system, c["code"], c["display"], tag))
        sink.add("term", (system, c["code"], c["display"], norm_term(c["display"]), "preferred"))
        parent = allc.get(c["parent"] or "")
        if parent and parent["kind"] == "category":          # skip block/chapter parents
            sink.add("relation", (system, c["code"], "is_a", c["parent"]))


# -------------------- CHV ----------------------
def load_chv(sink, path, stop_path=None, incorrect_path=None):
    """CHV maps consumer words to a UMLS concept (CUI). It gives no ICD/RxNorm/SNOMED codes."""
    stop = read_stop_cuis(stop_path)
    bad = read_incorrect_pairs(incorrect_path, norm_term)
    print(f"CHV: {len(stop)} stop concepts, {len(bad)} incorrect mappings loaded")
    seen, done, skipped = set(), set(), 0
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        for cui, umls, term, preferred in parse_chv(f, stop):
            n = norm_term(term)
            if len(n) < 3 or (cui, n) in seen:
                continue
            if (cui, n) in bad:
                skipped += 1
                continue
            seen.add((cui, n))
            if cui not in done:
                done.add(cui)
                sink.add("concept", ("CHV", cui, umls, None))
            sink.add("term", ("CHV", cui, term, n, "preferred" if preferred else "consumer"))
    print(f"CHV: skipped {skipped} incorrect (concept, string) pairs")

def main():
    kind, path = sys.argv[1], sys.argv[2]
    system = {"icd10": "ICD10", "chv": "CHV"}[kind]
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        for t in ("relation", "term", "concept"):            # idempotent: reload replaces
            cur.execute(f"DELETE FROM terminology.{t} WHERE system = %s", (system,))
        sink = Sink(raw)
        {"icd10": lambda: load_icd_claml(sink, path),
         "chv": lambda: load_chv(sink, path,
                                 sys.argv[3] if len(sys.argv) > 3 else None,
                                 sys.argv[4] if len(sys.argv) > 4 else None)}[kind]()
        sink.flush()
        cur.execute("SELECT count(*) FROM terminology.concept WHERE system = %s", (system,))
        n = cur.fetchone()[0]
        if n == 0:       # wrong file? roll back so the old data is NOT deleted
            raise RuntimeError(f"Loaded 0 {system} concepts: wrong file or format. "
                               "Nothing was changed.")
        for t in ("concept", "term", "relation"):
            cur.execute(f"ANALYZE terminology.{t}")
        raw.commit()
        print(system, "concepts:", n)
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()

if __name__ == "__main__":
    main()