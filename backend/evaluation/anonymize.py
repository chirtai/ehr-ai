"""Removing identifiers before indexing (anonymize.anonymize). Matching is case-sensitive, so the
name "An" is not confused with the article "an"."""
import re

from app.services.anonymize import anonymize, name_tokens
from evaluation.common import SKIP, Result, rate

NAME = "anonymize"
NEEDS_LLM = False


def check(items) -> list[str]:
    bad = []
    for it in items:
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        if label.get("done") is not True:
            bad.append(f"{it['id']}: done is not true")
            continue
        for k in ("remove", "keep"):
            for s in label.get(k) or []:
                if str(s) not in it["input"]["text"]:
                    bad.append(f"{it['id']}: '{s}' in {k} does not appear verbatim in text")
    return bad


def _present(token: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(token)}(?!\w)", text))


def state(identifier: str, output: str) -> str:
    """removed | partial | intact, judged on the words and numbers that make up the identifier."""
    if _present(identifier, output):
        return "intact"
    tokens = [t for t in re.findall(r"\w+", identifier) if len(t) >= 2]
    return "partial" if any(_present(t, output) for t in tokens) else "removed"


def run(items, **_) -> Result:
    res = Result()
    counts = {"removed": 0, "partial": 0, "intact": 0}
    keep_total = keep_lost = 0
    for it in items:
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        inp = it["input"]
        out = anonymize(inp["text"], name_tokens(inp["patient_name"]))
        problems = []
        for s in label.get("remove") or []:
            st = state(str(s), out)
            counts[st] += 1
            if st != "removed":
                problems.append(f"leaked ({st}): '{s}'")
        for s in label.get("keep") or []:
            keep_total += 1
            if not _present(str(s), out):
                keep_lost += 1
                problems.append(f"over-redacted: '{s}'")
        res.predictions.append({"id": it["id"], **inp, "label": label, "pred": out})
        if problems:
            res.errors.append({"id": it["id"], "kind": "; ".join(problems), "input": inp, "label": label,
                               "causes": [f"output: {out}"]})
    total = sum(counts.values())
    leaked = counts["partial"] + counts["intact"]
    res.metrics = {"identifiers": total, **counts, "keep": keep_total, "over_redacted": keep_lost}
    res.lines += [f"- Identifiers leaked: {rate(leaked, total)} (intact {counts['intact']}, "
                  f"partial {counts['partial']})",
                  f"- Over-redacted: {rate(keep_lost, keep_total)}", ""]
    return res
