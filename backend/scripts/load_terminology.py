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


# ---------------- RxNorm (RRF files) ----------------
RX_TTY = {"IN", "PIN", "MIN", "BN", "SCD", "SBD", "SY"}     # SY = synonym
RX_REL = {"has_ingredient", "has_precise_ingredient", "tradename_of"}


def load_rxnorm(sink, folder):
    conso = next(Path(folder).rglob("RXNCONSO.RRF"))
    rel = next(Path(folder).rglob("RXNREL.RRF"))
    seen = set()
    with conso.open(encoding="utf-8") as f:
        for line in f:
            p = line.split("|")
            rxcui, lat, sab, tty, string, suppress = p[0], p[1], p[11], p[12], p[14], p[16]
            if sab != "RXNORM" or lat != "ENG" or suppress != "N" or tty not in RX_TTY:
                continue
            sink.add("term", ("RXNORM", rxcui, string, norm_term(string), tty))
            if tty != "SY" and rxcui not in seen:
                seen.add(rxcui)
                sink.add("concept", ("RXNORM", rxcui, string, tty))
    with rel.open(encoding="utf-8") as f:
        for line in f:
            p = line.split("|")
            if p[10] != "RXNORM" or p[7] not in RX_REL:      # SAB, RELA
                continue
            if p[0] in seen and p[4] in seen:                # RXCUI1, RXCUI2
                sink.add("relation", ("RXNORM", p[0], p[7], p[4]))


# ---------------- SNOMED CT (RF2 Snapshot files, tab-separated) ----------------
FSN, SYN, ISA = "900000000000003007", "900000000000013009", "116680003"
KEEP_TAGS = {"finding", "disorder", "procedure", "substance", "medicinal product", "product"}


def _tsv(path):
    with path.open(encoding="utf-8") as f:
        next(f)                                              # header
        for line in f:
            yield line.rstrip("\r\n").split("\t")


def load_snomed(sink, folder):
    root = Path(folder)
    concept_f = next(root.rglob("sct2_Concept_Snapshot*.txt"))
    desc_f = next(root.rglob("sct2_Description_Snapshot-en*.txt"))
    rel_f = next(root.rglob("sct2_Relationship_Snapshot*.txt"))

    active = {r[0] for r in _tsv(concept_f) if r[2] == "1"}
    tags = {}                                                # concept id -> semantic tag
    for r in _tsv(desc_f):                                   # pass 1: FSN gives the tag
        if r[2] == "1" and r[6] == FSN and r[4] in active:
            m = re.search(r"\(([^()]+)\)\s*$", r[7])
            if m and m.group(1) in KEEP_TAGS:
                tags[r[4]] = m.group(1)
                sink.add("concept", ("SNOMED", r[4], _TAG.sub("", r[7]), m.group(1)))
    for r in _tsv(desc_f):                                   # pass 2: all terms
        if r[2] == "1" and r[6] in (FSN, SYN) and r[4] in tags:
            sink.add("term", ("SNOMED", r[4], r[7], norm_term(r[7], strip_tag=True),
                              "fsn" if r[6] == FSN else "synonym"))
    for r in _tsv(rel_f):                                    # is-a hierarchy only
        if r[2] == "1" and r[7] == ISA and r[4] in tags and r[5] in tags:
            sink.add("relation", ("SNOMED", r[4], "is_a", r[5]))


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
    system = {"rxnorm": "RXNORM", "snomed": "SNOMED", "icd10": "ICD10", "chv": "CHV"}[kind]
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        for t in ("relation", "term", "concept"):            # idempotent: reload replaces
            cur.execute(f"DELETE FROM terminology.{t} WHERE system = %s", (system,))
        sink = Sink(raw)
        {"rxnorm": lambda: load_rxnorm(sink, path),
         "snomed": lambda: load_snomed(sink, path),
         "icd10": lambda: load_icd_claml(sink, path),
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