"""Priority score and specialty routing (triage.assess)."""
from app.services import triage
from evaluation.common import SKIP, Result, rate, table

NAME = "triage"
NEEDS_LLM = False
SPECIALTIES = set(triage.SPECIALTY_ORDER) | {"general_medicine"}
LEVELS = list(triage.LEVEL_ORDER)


def check(items) -> list[str]:
    bad = []
    for it in items:
        level, spec = it["label"].get("level"), it["label"].get("specialty")
        if level == SKIP:
            continue
        if level not in triage.LEVEL_ORDER:
            bad.append(f"{it['id']}: level is missing or invalid ({level!r})")
        if not spec or not isinstance(spec, list) or set(spec) - SPECIALTIES:
            bad.append(f"{it['id']}: specialty must be a list drawn from {sorted(SPECIALTIES)}")
    return bad


def run(items, **_) -> Result:
    res = Result()
    confusion = {a: {b: 0 for b in LEVELS} for a in LEVELS}
    n = under = over = exact = spec_ok = 0
    for it in items:
        label, inp = it["label"], it["input"]
        if label["level"] == SKIP:
            continue
        r = triage.assess(inp["data"], age=inp["age"], chronic=inp["chronic"],
                          flag_level="soft" if inp.get("soft_flag") else None,
                          flag_category=inp.get("soft_flag"))
        n += 1
        d = triage.LEVEL_ORDER[r.level] - triage.LEVEL_ORDER[label["level"]]
        under += d < 0
        over += d > 0
        exact += d == 0
        ok_spec = r.specialty in label["specialty"]
        spec_ok += ok_spec
        confusion[label["level"]][r.level] += 1
        factors = [f"{f['factor']}(+{f['points']}): {f['detail']}" for f in r.reasons]
        res.predictions.append({"id": it["id"], **inp, "label": label,
                                "pred": {"level": r.level, "score": r.score, "specialty": r.specialty}})
        kinds = []
        if d:
            kinds.append(f"{'UNDER-TRIAGED' if d < 0 else 'over-triaged'}: {r.level} (score {r.score}), "
                         f"expected {label['level']}")
        if not ok_spec:
            kinds.append(f"wrong specialty: {r.specialty}, expected {label['specialty']}")
        if kinds:
            res.errors.append({"id": it["id"], "kind": "; ".join(kinds), "input": inp, "label": label,
                               "causes": factors})
    res.metrics = {"n": n, "under": under, "over": over, "exact": exact, "specialty_correct": spec_ok,
                   "confusion": confusion}
    res.lines += [f"- Below the label (under-triage): {rate(under, n)}",
                  f"- Above the label (over-triage): {rate(over, n)}",
                  f"- Correct level: {rate(exact, n)}",
                  f"- Correct specialty: {rate(spec_ok, n)}", "",
                  "Confusion matrix (rows = label, columns = system):", ""]
    res.lines += table(["label \\ system"] + LEVELS, [[a] + [confusion[a][b] for b in LEVELS] for a in LEVELS])
    return res
