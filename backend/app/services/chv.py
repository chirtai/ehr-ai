import re

_CUI = re.compile(r"\bC\d{7}\b")

def _tsv_rows(path):
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        for line in f:
            yield line.rstrip("\r\n").split("\t")


def read_stop_cuis(path):
    out = set()
    if path:
        for row in _tsv_rows(path):
            if row and _CUI.fullmatch(row[0].strip()):
                out.add(row[0].strip())
    return out

def read_incorrect_pairs(path, norm):
    """(CUI, normalized consumer string) pairs that CHV says are WRONG mappings.

    Columns: CUI, UMLS_PREFERRED_NAME, INCORRECT (the consumer string). First row = header."""
    out = set()
    if path:
        for row in _tsv_rows(path):
            if len(row) >= 3 and _CUI.fullmatch(row[0].strip()):
                n = norm(row[2])
                if n:
                    out.add((row[0].strip(), n))
    return out


def parse_chv(lines, stop=frozenset()):
    for line in lines:
        p = line.rstrip("\r\n").split("\t")
        if len(p) < 6 or not _CUI.fullmatch(p[0]) or p[0] in stop:
            continue
        term = p[1].strip()
        if term:
            yield p[0], p[2].strip() or term, term, p[5].strip().lower() == "yes"