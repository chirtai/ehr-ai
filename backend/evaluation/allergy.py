"""Drug / allergy conflict check (clinical.check_allergy)."""
from app.services import clinical
from evaluation.common import SKIP, Result, rate, table

NAME = "allergy"
NEEDS_LLM = False


def check(items) -> list[str]:
    return [f"{it['id']}: conflict is not labelled (yes/no)" for it in items
            if it["label"].get("conflict") != SKIP and not isinstance(it["label"].get("conflict"), bool)]


def run(items, **_) -> Result:
    res = Result()
    count = {True: {"conflict": 0, "clear": 0, "not_checked": 0},
             False: {"conflict": 0, "clear": 0, "not_checked": 0}}
    for it in items:
        label = it["label"]
        if label["conflict"] == SKIP:
            continue
        inp = it["input"]
        r = clinical.check_allergy(inp["drug"], inp["ingredients"], inp["allergies"])
        count[label["conflict"]][r.status] += 1
        res.predictions.append({"id": it["id"], **inp, "label": label, "pred": r.status})
        wrong = (label["conflict"] and r.status != "conflict") or (not label["conflict"] and r.status == "conflict")
        if wrong:
            kind = ("MISSED, reported 'clear'" if r.status == "clear" else "missed (not_checked)") \
                if label["conflict"] else "false conflict"
            res.errors.append({"id": it["id"], "kind": kind, "input": inp, "label": label,
                               "causes": [w["detail"] for w in r.warnings] or [r.note]})
    yes, no = count[True], count[False]
    ny, nn = sum(yes.values()), sum(no.values())
    res.metrics = {"conflict_cases": yes, "no_conflict_cases": no}
    res.lines += [f"- Conflicts detected: {rate(yes['conflict'], ny)}",
                  f"- **Missed and reported 'clear'**: {rate(yes['clear'], ny)}",
                  f"- Missed but reported not_checked: {rate(yes['not_checked'], ny)}",
                  f"- False conflicts: {rate(no['conflict'], nn)}",
                  f"- not_checked when there is no conflict: {rate(no['not_checked'], nn)}", ""]
    res.lines += table(["label \\ system", "conflict", "clear", "not_checked"],
                       [["conflict"] + list(yes.values()), ["no conflict"] + list(no.values())])
    return res
