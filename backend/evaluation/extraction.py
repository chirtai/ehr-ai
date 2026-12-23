"""Fact extraction from one patient turn (interview.extract)."""
from app.services import interview
from evaluation.common import SKIP, Result, has_any, num, percentile, prf, progress, rate, record_llm, table

NAME = "extraction"
NEEDS_LLM = True
FIELDS = ["symptom", "duration", "severity", "location", "negative", "medication"]
ATTRS = ("duration", "severity", "location")


def check_facts(label: dict, iid: str) -> list[str]:
    bad = []
    for s in label.get("symptoms") or []:
        if not isinstance(s, dict) or not isinstance(s.get("name"), list) or not s["name"]:
            bad.append(f"{iid}: every symptom needs name: [keyword]")
            continue
        for k in ("duration", "location"):
            if k in s and not isinstance(s[k], list):
                bad.append(f"{iid}: {k} must be a list of keywords")
        if "severity" in s and not (isinstance(s["severity"], int) and 0 <= s["severity"] <= 10):
            bad.append(f"{iid}: severity must be a number 0-10")
    for k in ("negatives", "medications"):
        if not all(isinstance(x, list) and x for x in label.get(k) or []):
            bad.append(f"{iid}: {k} must be a list of keyword lists, e.g. [[fever]]")
    return bad


def check(items) -> list[str]:
    bad = []
    for it in items:
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        if label.get("done") is not True:
            bad.append(f"{it['id']}: done is not true")
            continue
        if not isinstance(label.get("wants_to_stop"), bool):
            bad.append(f"{it['id']}: wants_to_stop is not labelled (true/false)")
        bad += check_facts(label, it["id"])
    return bad


def _low(values) -> set[str]:
    return {str(v).strip().lower() for v in values or []}


def score_facts(gold: dict, pred: dict, current: dict) -> tuple[dict, list[str]]:
    """Compare predicted facts (ClinicalUpdate dump, or final stored data) with the gold keywords.
    Returns ({field: [tp, fp, fn]}, descriptions of every miss / extra). Items already in `current`
    are never counted as new."""
    count = {f: [0, 0, 0] for f in FIELDS}
    notes: list[str] = []
    old_syms = {str(s.get("name", "")).lower(): s for s in current.get("symptoms") or []}
    old_names = set(old_syms) | _low(current.get("associated_symptoms")) | _low([current.get("chief_complaint")])

    items = [dict(s) for s in pred.get("symptoms") or []]
    items += [{"name": a} for a in pred.get("associated_symptoms") or []]
    chief = pred.get("chief_complaint")
    if chief and not any(str(chief).lower() == str(i["name"]).lower() for i in items):
        gold_hit = [g for g in gold.get("symptoms") or [] if has_any(chief, g["name"])]
        if not any(has_any(i["name"], g["name"]) for g in gold_hit for i in items):
            items.append({"name": chief})

    golds = gold.get("symptoms") or []
    used_attrs: set[tuple[int, str]] = set()
    for g in golds:
        matched = [(n, i) for n, i in enumerate(items) if has_any(i["name"], g["name"])]
        if not any(has_any(o, g["name"]) for o in old_names if o):      # a NEW symptom
            count["symptom"][0 if matched else 2] += 1
            if not matched:
                notes.append(f"missing symptom {g['name']}")
        for a in ATTRS:
            if g.get(a) is None:
                continue
            good = [n for n, i in matched if i.get(a) is not None and
                    (i[a] == g[a] if a == "severity" else has_any(i[a], g[a]))]
            if a == "location":          # "sore throat": the body part inside the name counts as recorded
                good += [n for n, i in matched if n not in good and has_any(i["name"], g[a])]
            count[a][0 if good else 2] += 1
            used_attrs.update((n, a) for n in good)
            if not good:
                got = [i.get(a) for _, i in matched if i.get(a) is not None]
                notes.append(f"missing/wrong {a}={g[a]} of {g['name']} (got {got or 'nothing'})")

    for n, i in enumerate(items):
        name = str(i["name"]).lower()
        gold_match = any(has_any(name, g["name"]) for g in golds)
        if not gold_match and name not in old_names:
            count["symptom"][1] += 1
            denied = any(has_any(name, k) for k in gold.get("negatives") or [])
            notes.append(f"DENIED finding recorded as a symptom: '{name}'" if denied else f"extra symptom '{name}'")
        for a in ATTRS:
            v = i.get(a)
            if v is None or (n, a) in used_attrs or old_syms.get(name, {}).get(a) == v:
                continue
            if any(g.get(a) is not None and has_any(name, g["name"]) for g in golds):
                if any(m_a == a and has_any(items[m_n]["name"], g["name"])
                       for m_n, m_a in used_attrs for g in golds if has_any(name, g["name"])):
                    continue                        # same gold fact, stored twice
            count[a][1] += 1
            notes.append(f"extra/wrong {a}='{v}' in '{name}'")

    for field, key, goldkey in (("negative", "pertinent_negatives", "negatives"),
                                ("medication", "current_medications", "medications")):
        old = _low(current.get(key))
        got = [str(x) for x in pred.get(key) or []]
        wanted = gold.get(goldkey) or []
        for k in wanted:
            found = any(has_any(x, k) for x in got)
            count[field][0 if found else 2] += 1
            if not found:
                notes.append(f"missing {field} {k}")
        for x in got:
            if x.lower() not in old and not any(has_any(x, k) for k in wanted):
                count[field][1] += 1
                notes.append(f"extra {field} '{x}'")
    return count, notes


def summarize(totals: dict) -> tuple[dict, list[str]]:
    m = {f: prf(*totals[f]) for f in FIELDS}
    m["all"] = prf(*(sum(totals[f][k] for f in FIELDS) for k in range(3)))
    lines = table(["Field", "Precision", "Recall", "F1", "correct / extra / missing"],
                  [[f, num(v["precision"]), num(v["recall"]), num(v["f1"]),
                    f"{v['tp']} / {v['fp']} / {v['fn']}"] for f, v in m.items()])
    return m, lines


def run(items, **_) -> Result:
    res = Result()
    totals = {f: [0, 0, 0] for f in FIELDS}
    n = rejected = llm_errors = stop_ok = clean = false_stop = missed_stop = 0
    secs = []
    for i, it in enumerate(items, 1):
        progress(NAME, i, len(items))
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        inp = it["input"]
        current = inp.get("current") or {}
        n += 1
        causes = []
        with record_llm() as calls:
            try:
                upd = interview.extract(inp["assistant"], inp["message"], current)
                if upd is None:
                    rejected += 1
                    causes.append("output rejected by the schema, whole turn lost")
            except Exception as e:
                llm_errors += 1
                upd = None
                causes.append(f"LLM error: {type(e).__name__}")
        raw = [c["raw"] for c in calls]           # one entry per model call
        secs += [sum(c["secs"] for c in calls)] if calls and not any(c["error"] for c in calls) else []
        pred = upd.model_dump(exclude_none=True) if upd else {}
        counts, notes = score_facts(label, pred, current)
        for f in FIELDS:
            totals[f] = [a + b for a, b in zip(totals[f], counts[f])]
        stop = bool(upd and upd.wants_to_stop)
        stop_ok += stop == label["wants_to_stop"]
        if stop != label["wants_to_stop"]:
            false_stop += stop
            missed_stop += not stop
            notes.append(f"wants_to_stop={stop}, expected {label['wants_to_stop']}")
        clean += not notes and not causes
        res.predictions.append({"id": it["id"], **inp, "label": label, "pred": pred, "raw": raw})
        if notes or causes:
            res.errors.append({"id": it["id"], "kind": "; ".join(notes or causes), "input": inp,
                               "label": label, "causes": causes + [f"raw: {raw}"]})

    res.metrics, lines = summarize(totals)
    res.metrics.update(turns=n, clean_turns=clean, rejected=rejected, llm_errors=llm_errors,
                       stop_correct=stop_ok, false_stop=false_stop, missed_stop=missed_stop,
                       p50=percentile(secs, .5), p95=percentile(secs, .95))
    res.lines += lines
    res.lines += [f"- Fully correct turns: {rate(clean, n)}",
                  f"- wants_to_stop correct: {rate(stop_ok, n)} (false stops {false_stop}, missed stops {missed_stop})",
                  f"- Output rejected by the schema: {rate(rejected, n)}; LLM call errors: {llm_errors}"]
    if secs:
        res.lines += [f"- Latency: p50 {percentile(secs, .5):.1f}s, p95 {percentile(secs, .95):.1f}s"]
    res.lines.append("")
    return res
