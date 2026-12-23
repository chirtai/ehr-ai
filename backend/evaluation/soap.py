"""SOAP draft: does the template keep every fact, and what does the LLM rewrite do.

Meaning errors cannot be judged by code, so the outputs go to a BLIND review sheet (no
accept/reject shown) that a person fills in; score_review() joins it with the automatic verdicts."""
import json
from types import SimpleNamespace

import yaml

from app.services import soap, triage
from evaluation.common import Result, rate, record_llm, table

NAME = "soap"
NEEDS_LLM = False
RUNS = 3
VERDICTS = ("ok", "wrong_meaning", "missing_info")


def check(items) -> list[str]:
    return []                      # inputs only


def facts(data: dict, ctx: dict) -> list[str]:
    out = []
    for s in data.get("symptoms") or []:
        out += [str(s[k]) for k in ("name", "duration", "location", "modifiers") if s.get(k)]
        if s.get("severity") is not None:
            out.append(f"severity {s['severity']}/10")
    for k in ("associated_symptoms", "pertinent_negatives", "current_medications"):
        out += data.get(k) or []
    for k in ("chronic", "surgeries", "family", "allergies"):
        out += ctx.get(k) or []
    return out


def draft_for(inp: dict) -> dict:
    data, ctx = inp["data"], inp["ctx"]
    r = triage.assess(data, age=ctx.get("age"), chronic=ctx.get("chronic") or [])
    enc = SimpleNamespace(red_flag_level=None, red_flag_type=None, red_flag_source=None, status="waiting",
                          triage_score=r.score, triage_level=r.level, specialty=r.specialty,
                          triage_reasons=r.reasons)
    return soap.build_template(data=data, ctx=ctx, enc=enc, first_message=inp.get("first_message"))


def run(items, use_llm: bool = True, runs: int = RUNS, **_) -> Result:
    res = Result()
    total_facts = missing = accepted = tries = llm_errors = 0
    reasons: dict[str, int] = {}
    sheet = []
    for i, it in enumerate(items, 1):
        draft = draft_for(it["input"])
        wanted = facts(it["input"]["data"], it["input"]["ctx"])
        lost = [f for f in wanted if f.lower() not in draft["S"].lower()]
        total_facts += len(wanted)
        missing += len(lost)
        if lost:
            res.errors.append({"id": it["id"], "kind": "template is missing facts", "input": it["input"],
                               "causes": lost})
        pred = {"id": it["id"], "template_S": draft["S"], "missing": lost, "runs": []}
        res.predictions.append(pred)
        if not use_llm:
            continue
        seen: dict[str, dict] = {}
        for r in range(1, runs + 1):
            print(f"  {NAME}: {i}/{len(items)} run {r}/{runs}", flush=True)
            with record_llm() as calls:
                polished, problems = soap.polish_subjective(draft)
            tries += 1
            raw = calls[-1]["raw"] if calls else None
            try:
                text = json.loads(raw)["S"].strip()
            except Exception:
                text = None
                llm_errors += 1
            accepted += polished is not None
            for p in problems:
                key = p.split(":")[0]
                reasons[key] = reasons.get(key, 0) + 1
            pred["runs"].append({"accepted": polished is not None, "problems": problems, "text": text,
                                 "raw": raw, "secs": calls[-1]["secs"] if calls else None})
            if problems:
                res.errors.append({"id": f"{it['id']}#{r}", "kind": "rewrite rejected", "input": None,
                                   "causes": problems + [f"output: {text or raw}"]})
            if text:
                entry = seen.setdefault(text, {"case": it["id"], "runs": [], "facts": draft["meta"]["s_body"],
                                               "rewrite": text, "verdict": None, "note": ""})
                entry["runs"].append(r)
        sheet += list(seen.values())

    res.metrics = {"cases": len(items), "facts": total_facts, "template_missing": missing,
                   "tries": tries, "accepted": accepted, "reasons": reasons, "unusable_output": llm_errors}
    res.lines += [f"- Facts kept by the template: {rate(total_facts - missing, total_facts)}"]
    if use_llm:
        res.lines += [f"- Rewrites accepted by the checker: {rate(accepted, tries)} "
                      "(runs of the same case are not independent, so the interval is only indicative)",
                      f"- Unusable output: {llm_errors}/{tries}", ""]
        res.lines += table(["Rejection reason", "count"], sorted(reasons.items(), key=lambda x: -x[1]))
        res.metrics["sheet"] = sheet
        res.lines += ["Wrong meaning in accepted rewrites and wrongly rejected rewrites: "
                      "**not measured** (`soap_review.yaml` is not graded yet).", ""]
    else:
        res.lines.append("")
    return res


HEADER = ("# Grade each rewrite: compare `rewrite` with `facts`.\n"
          "# verdict: ok (correct and complete) | wrong_meaning (wrong or added information) "
          "| missing_info (lost information)\n"
          "# Then run: python -m evaluation.run --score-soap <path to this file>\n")


def write_sheet(path, sheet: list[dict]) -> None:
    path.write_text(HEADER + yaml.safe_dump(sheet, allow_unicode=True, sort_keys=False, width=100),
                    encoding="utf-8")


def score_review(sheet: list[dict], predictions: list[dict]) -> list[str]:
    bad = [f"{e['case']} runs {e['runs']}" for e in sheet if e.get("verdict") not in VERDICTS]
    if bad:
        raise SystemExit("Not graded yet: " + ", ".join(bad))
    by_case = {p["id"]: p["runs"] for p in predictions}
    acc = {v: 0 for v in VERDICTS}
    rej = {v: 0 for v in VERDICTS}
    lines = []
    for e in sheet:
        for r in e["runs"]:
            run_ = by_case[e["case"]][r - 1]
            (acc if run_["accepted"] else rej)[e["verdict"]] += 1
            if run_["accepted"] != (e["verdict"] == "ok"):
                kind = "WRONGLY ACCEPTED" if run_["accepted"] else "wrongly rejected"
                lines.append(f"- {kind} {e['case']}#{r}: verdict={e['verdict']} {e.get('note') or ''} "
                             f"{'; '.join(run_['problems'])}")
    n_acc, n_rej = sum(acc.values()), sum(rej.values())
    return ["## SOAP: grading results", "",
            f"- Accepted but wrong: {rate(n_acc - acc['ok'], n_acc)} "
            f"(wrong meaning {acc['wrong_meaning']}, missing information {acc['missing_info']})",
            f"- Rejected but actually correct: {rate(rej['ok'], n_rej)}", ""] + lines
