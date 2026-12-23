"""Finding similar signed cases: parse_query + search, as api/search.py does, on an in-memory index."""
from datetime import datetime, timezone

from qdrant_client import QdrantClient

from app.config import settings
from app.services import vector
from evaluation.common import SKIP, Result, table

NAME = "retrieval"
NEEDS_LLM = False


def check(data) -> list[str]:
    known = {n["id"] for n in data["notes"]}
    bad = []
    for it in data["queries"]:
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        if label.get("done") is not True:
            bad.append(f"{it['id']}: done is not true")
        elif not isinstance(label.get("relevant"), list) or set(label["relevant"]) - known:
            bad.append(f"{it['id']}: relevant must be a list of note ids (n01...)")
    return bad


def _uuid(note_id: str) -> str:
    return f"00000000-0000-0000-0000-{int(note_id.lstrip('n')):012d}"


def _inputs(n: dict) -> vector.NoteInputs:
    code, display = n["dx"]
    return vector.NoteInputs(
        encounter_id=_uuid(n["id"]), age=n["age"], sex=n["sex"], specialty=n["specialty"],
        soap={"S": f"Reported symptoms: {n['details']}. Per chart: {n['age']}-year-old.",
              "O": "Examination recorded.", "A": display, "P": "Prescribed " + ", ".join(n["drugs"]) + "."},
        diagnoses=[(code, display)], prescriptions=[{"drug": d, "ingredients": []} for d in n["drugs"]],
        allergies=n["allergies"], names=[], signed_at=datetime(2026, 1, 1, tzinfo=timezone.utc))


def run(data, use_llm: bool = True, **_) -> Result:
    res = Result()
    old = settings.qdrant_collection
    settings.qdrant_collection = "eval_notes"          # in memory only: the real index is not touched
    try:
        client = QdrantClient(":memory:")
        ids = {}
        for n in data["notes"]:
            vector.index_inputs(_inputs(n), client)
            ids[_uuid(n["id"])] = n["id"]
        rows = []
        for it in data["queries"]:
            label = it["label"]
            if label.get("done") == SKIP:
                continue
            q = it["input"]["q"]
            f = vector.parse_query(q, use_llm=settings.search_llm_parse and use_llm)
            top = [ids[h["encounter_id"]] for h in vector.search(f, limit=10, client=client)]
            rel = set(label["relevant"])
            p5 = len(rel & set(top[:5])) / 5
            p5_max = min(len(rel), 5) / 5
            recall = len(rel & set(top)) / len(rel) if rel else None
            rank = next((i for i, x in enumerate(top, 1) if x in rel), None)
            mrr = (1 / rank if rank else 0.0) if rel else None
            rows.append({"id": it["id"], "q": q, "p5": p5, "p5_max": p5_max, "recall10": recall, "mrr": mrr,
                         "filters": vector.describe(f), "top": top, "relevant": sorted(rel)})
            missed = sorted(rel - set(top[:5]))
            if missed:
                plain = vector.SearchFilters(text=q)
                order = [ids[h["encounter_id"]] for h in vector.search(plain, limit=len(ids), client=client)]
                causes = [f"filters: {vector.describe(f)}", f"top 10: {top}"]
                causes += [f"{m}: "
                           f"{'filtered out or outside the top 10' if m not in top else f'rank {top.index(m) + 1}'}; "
                           f"rank without filters: {order.index(m) + 1}" for m in missed]
                res.errors.append({"id": it["id"], "kind": f"missing from the top 5: {missed}", "input": it["input"],
                                   "label": label, "causes": causes})
    finally:
        settings.qdrant_collection = old
    res.predictions = rows

    def mean(k):
        vals = [r[k] for r in rows if r[k] is not None and r["relevant"]]
        return sum(vals) / len(vals) if vals else None

    res.metrics = {"queries": len(rows), "p5": mean("p5"), "p5_max": mean("p5_max"),
                   "recall10": mean("recall10"), "mrr": mean("mrr"), "model": vector.model_name()}
    if rows and res.metrics["p5"] is not None:
        res.lines += [f"- mean precision@5: {res.metrics['p5']:.2f} (maximum reachable with these labels: "
                      f"{res.metrics['p5_max']:.2f})",
                      f"- recall@10: {res.metrics['recall10']:.2f}", f"- MRR: {res.metrics['mrr']:.2f}",
                      f"- Embedding model: {vector.model_name()}; {len(data['notes'])} notes", ""]
        res.lines += table(["Query", "P@5 / maximum", "recall@10", "filters"],
                           [[r["q"], f"{r['p5']:.1f} / {r['p5_max']:.1f}",
                             "n/a" if r["recall10"] is None else f"{r['recall10']:.2f}", r["filters"]]
                            for r in rows])
    return res
