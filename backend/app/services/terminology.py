import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class Candidate:
    code: str
    display: str
    score: float
    method: str

_TAG = re.compile(r"\s*\([^()]*\)\s*$")     # SNOMED semantic tag: "Chest pain (finding)"


def norm_term(s: str, strip_tag: bool = False) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    if strip_tag:
        s = _TAG.sub("", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def link(db: Session, raw: str, system: str, tags: tuple[str, ...] | None = None,
         limit: int = 5) -> list[Candidate]:
    """Suggest codes for free text. Exact normalized match first, then trigram similarity.

    The result is a SUGGESTION. Never use it to trigger red flags or lower a priority.
    """
    n = norm_term(raw)
    if len(n) < 3:
        return []
    p = {"s": system, "n": n, "lim": limit, "tags": list(tags) if tags else None}
    tag_sql = "AND (:tags IS NULL OR c.tag = ANY(:tags))"
    join = "JOIN terminology.concept c ON c.system = t.system AND c.code = t.code"

    rows = db.execute(text(f"""
        SELECT DISTINCT c.code, c.display FROM terminology.term t {join}
        WHERE t.system = :s AND t.norm = :n {tag_sql} LIMIT :lim"""), p).all()
    if rows:
        return [Candidate(r.code, r.display, 1.0, "exact") for r in rows]

    rows = db.execute(text(f"""
        SELECT c.code, c.display, max(similarity(t.norm, :n)) AS sim
        FROM terminology.term t {join}
        WHERE t.system = :s AND t.norm % :n {tag_sql}
        GROUP BY c.code, c.display ORDER BY sim DESC LIMIT :lim"""), p).all()
    return [Candidate(r.code, r.display, float(r.sim), "fuzzy") for r in rows if r.sim >= 0.55]


def search_icd(db: Session, query: str, limit: int = 10, leaf_only: bool = True) -> list[Candidate]:
    """Search ICD-10 for the diagnosis picker. word_similarity scores how well a SHORT query
    fits inside a LONG description ("chest pain" inside "chest pain, unspecified")."""
    n = norm_term(query)
    if len(n) < 3:
        return []
    rows = db.execute(text("""
        SELECT c.code, c.display, max(word_similarity(:n, t.norm)) AS sim
        FROM terminology.term t
        JOIN terminology.concept c ON c.system = t.system AND c.code = t.code
        WHERE t.system = 'ICD10'
          AND (:leaf = false OR c.tag = 'leaf')
          AND word_similarity(:n, t.norm) >= 0.6
        GROUP BY c.code, c.display
        ORDER BY sim DESC, length(c.display), c.code
        LIMIT :lim"""), {"n": n, "leaf": leaf_only, "lim": limit}).all()
    return [Candidate(r.code, r.display, float(r.sim), "fuzzy") for r in rows]


def search_drugs(db: Session, query: str, limit: int = 10) -> list[dict]:
    """Prefix search over RxNorm names for the prescription picker."""
    n = norm_term(query)
    if len(n) < 3:
        return []
    rows = db.execute(text("""
        SELECT c.code, c.display, c.tag
        FROM terminology.concept c
        JOIN terminology.term t ON t.system = c.system AND t.code = c.code
        WHERE c.system = 'RXNORM' AND c.tag IN ('IN','MIN','PIN','BN','SCD','SBD')
          AND t.norm LIKE :p
        GROUP BY c.code, c.display, c.tag
        ORDER BY CASE c.tag WHEN 'IN' THEN 0 WHEN 'MIN' THEN 1 WHEN 'BN' THEN 2 ELSE 3 END,
                 length(c.display)
        LIMIT :lim"""), {"p": n + "%", "lim": limit}).all()
    return [{"code": r.code, "display": r.display, "tag": r.tag} for r in rows]