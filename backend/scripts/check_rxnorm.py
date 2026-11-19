"""Sanity checks on the loaded RxNorm data, using well-known drugs.  python -m scripts.check_rxnorm"""
import sys

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services import terminology as t
from app.services.clinical import check_allergy

failed = 0


def check(name, ok, extra=""):
    global failed
    failed += not ok
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


def find(db, tag, like):
    r = db.execute(text("SELECT code, display FROM terminology.concept WHERE system='RXNORM' AND tag=:t "
                        "AND display ILIKE :l ORDER BY length(display), display LIMIT 1"), {"t": tag, "l": like}).first()
    return (r.code, r.display) if r else (None, None)


def main() -> int:
    db = SessionLocal()
    n = db.execute(text("SELECT count(*) FROM terminology.concept WHERE system='RXNORM'")).scalar()
    check("RxNorm is loaded", n > 0, f"{n} concepts")
    if not n:
        return 1

    # drug -> active ingredient(s): the path the allergy check depends on
    cases = [("SCD", "amoxicillin 500 MG Oral Capsule", {"amoxicillin"}),
             ("SCD", "ibuprofen 400 MG Oral Tablet", {"ibuprofen"}),
             ("BN", "Tylenol", {"acetaminophen"}),
             ("MIN", "amoxicillin / clavulanate", {"amoxicillin", "clavulanate"}),
             ("SBD", "%[Augmentin]", {"amoxicillin", "clavulanate"}),
             ("PIN", "amoxicillin %", {"amoxicillin"}),
             ("IN", "ibuprofen", {"ibuprofen"})]
    for tag, like, expected in cases:
        code, display = find(db, tag, like)
        if code is None:
            check(f"{tag} {like}: concept exists", False, "not in this release / subset")
            continue
        got = {n.lower() for _, n in t.ingredients_of(db, code)}
        check(f"{tag} '{display[:48]}' -> {sorted(expected)}", got == expected, f"got {sorted(got)}")

    # an ingredient must never expand into the products that contain it
    code, _ = find(db, "IN", "ibuprofen")
    check("an ingredient returns only itself", len(t.ingredients_of(db, code)) == 1)
    check("an unknown code returns nothing", t.ingredients_of(db, "0") == [])

    # the pickers
    top = t.search_drugs(db, "amox", limit=5)
    check("search_drugs('amox') lists ingredients first", bool(top) and top[0]["tag"] in ("IN", "MIN", "BN"),
          ", ".join(f"{x['display'][:22]} ({x['tag']})" for x in top[:3]))
    check("search_drugs('tylen') finds the brand", any("tylenol" in x["display"].lower() for x in t.search_drugs(db, "tylen")))
    check("link('acetaminophen') is an exact match", bool(t.link(db, "acetaminophen", "RXNORM")) and t.link(db, "acetaminophen", "RXNORM")[0].method == "exact")

    # RxNorm uses US names: informational only. Names it lacks are covered by the alias table in clinical.py
    for word in ("acetaminophen", "paracetamol", "panadol", "hapacol"):
        hits = t.link(db, word, "RXNORM", tags=("IN", "BN"))
        print(f"INFO {word!r:15} -> {[(h.display, h.method) for h in hits[:2]] or 'no RxNorm term'}")

    # end to end with the allergy check used when prescribing
    code, display = find(db, "SCD", "amoxicillin 500 MG Oral Capsule")
    if code:
        names = [n for _, n in t.ingredients_of(db, code)]
        r = check_allergy(display, names, ["Penicillin"])
        check("penicillin allergy + amoxicillin capsule -> conflict", r.status == "conflict", r.status)
        r = check_allergy(display, names, ["Sulfa drugs"])
        check("sulfa allergy + amoxicillin capsule -> clear", r.status == "clear", r.status)
    print("\nALL PASSED" if not failed else f"\n{failed} CHECK(S) FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
