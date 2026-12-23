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
            bad.append(f"{it['id']}: level chưa gán hoặc sai ({level!r})")
        if not spec or not isinstance(spec, list) or set(spec) - SPECIALTIES:
            bad.append(f"{it['id']}: specialty phải là danh sách trong {sorted(SPECIALTIES)}")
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
            kinds.append(f"{'CHẤM THẤP' if d < 0 else 'chấm cao'}: {r.level} ({r.score}đ), đúng là {label['level']}")
        if not ok_spec:
            kinds.append(f"sai chuyên khoa: {r.specialty}, đúng là {label['specialty']}")
        if kinds:
            res.errors.append({"id": it["id"], "kind": "; ".join(kinds), "input": inp, "label": label,
                               "causes": factors})
    res.metrics = {"n": n, "under": under, "over": over, "exact": exact, "specialty_correct": spec_ok,
                   "confusion": confusion}
    res.lines += [f"- Chấm thấp hơn nhãn (under): {rate(under, n)}",
                  f"- Chấm cao hơn nhãn (over): {rate(over, n)}",
                  f"- Đúng mức: {rate(exact, n)}",
                  f"- Đúng chuyên khoa: {rate(spec_ok, n)}", "",
                  "Ma trận nhầm lẫn (hàng = nhãn, cột = hệ thống):", ""]
    res.lines += table(["nhãn \\ hệ thống"] + LEVELS, [[a] + [confusion[a][b] for b in LEVELS] for a in LEVELS])
    return res
