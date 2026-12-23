"""Turning a doctor's question into search filters (vector.parse_query)."""
from app.config import settings
from app.services import vector
from evaluation.common import SKIP, Result, rate, table

NAME = "query_parse"
NEEDS_LLM = False
FIELDS = ["sex", "min_age", "max_age", "icd10", "drugs", "specialty"]
SPECIALTIES = set(vector._SPECIALTY_WORDS.values())


def check(items) -> list[str]:
    bad = []
    for it in items:
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        if label.get("done") is not True:
            bad.append(f"{it['id']}: done chưa là true")
            continue
        if label.get("sex") not in (None, "M", "F"):
            bad.append(f"{it['id']}: sex là M, F hoặc trống")
        for k in ("min_age", "max_age"):
            if label.get(k) is not None and not isinstance(label[k], int):
                bad.append(f"{it['id']}: {k} là số hoặc trống")
        for k in ("icd10", "drugs"):
            if not isinstance(label.get(k), list):
                bad.append(f"{it['id']}: {k} phải là danh sách")
        if label.get("specialty") not in SPECIALTIES | {None}:
            bad.append(f"{it['id']}: specialty trống hoặc trong {sorted(SPECIALTIES)}")
    return bad


def _norm(field: str, v):
    if field == "drugs":
        return sorted({str(x).lower().strip() for x in v or []})
    if field == "icd10":
        return sorted({str(x).upper().strip() for x in v or []})
    return v


def run(items, use_llm: bool = True, **_) -> Result:
    res = Result()
    llm_parse = settings.search_llm_parse and use_llm
    n = exact = 0
    stats = {f: {"wanted": 0, "hit": 0, "empty": 0, "false": 0} for f in FIELDS}
    for it in items:
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        got = vector.parse_query(it["input"]["q"], use_llm=llm_parse)
        n += 1
        wrong = []
        for f in FIELDS:
            want, have = _norm(f, label.get(f)), _norm(f, getattr(got, f))
            s = stats[f]
            if want in (None, []):
                s["empty"] += 1
                s["false"] += have not in (None, [])
            else:
                s["wanted"] += 1
                s["hit"] += have == want
            if want != have:
                wrong.append(f"{f}: nhận {have}, đúng là {want}")
        exact += not wrong
        res.predictions.append({"id": it["id"], **it["input"], "label": label, "pred": vector.describe(got)})
        if wrong:
            res.errors.append({"id": it["id"], "kind": "; ".join(wrong), "input": it["input"], "label": label,
                               "causes": [f"bộ lọc áp dụng: {vector.describe(got)}"]})
    res.metrics = {"n": n, "exact": exact, "fields": stats, "llm_parse": llm_parse}
    res.lines += [f"- Đúng toàn bộ bộ lọc: {rate(exact, n)} (SEARCH_LLM_PARSE={llm_parse})", ""]
    res.lines += table(["Trường", "Đúng khi câu có nêu", "Lọc nhầm khi câu không nêu"],
                       [[f, rate(s["hit"], s["wanted"]), rate(s["false"], s["empty"])] for f, s in stats.items()])
    return res
