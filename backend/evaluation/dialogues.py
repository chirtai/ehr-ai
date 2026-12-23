"""Whole intake conversations (interview.run_turn) against scripted patients."""
import re

from app.api.chat import GREETING
from app.services import interview
from app.services.context import _to_prompt_text
from evaluation import extraction
from evaluation.common import SKIP, Result, rate, record_llm, table

NAME = "dialogues"
NEEDS_LLM = True
RUNS = 3

# Which scripted answer the patient gives, decided by the wording of the question (first match wins)
ROUTES = [
    ("medications", r"medic|drug|pill|tablet|taking anything|treatment"),
    ("severity", r"scale|0 to 10|1 to 10|how bad|how severe|rate|intens|how strong"),
    ("duration", r"how long|when did|since when|start|began|begin|first notice"),
    ("associated", r"other symptom|any other|associated|along with|accompan|anything else.*(notic|feel|experienc)"),
    ("location", r"where|which (part|side|area)|locat"),
]


def route(question: str) -> str:
    q = question.lower()
    return next((key for key, rx in ROUTES if re.search(rx, q)), "other")


def check(items) -> list[str]:
    bad = []
    for it in items:
        label = it["label"]
        if label.get("done") == SKIP:
            continue
        if label.get("done") is not True:
            bad.append(f"{it['id']}: done is not true")
            continue
        bad += extraction.check_facts(label, it["id"])
    return bad


def converse(persona: dict) -> dict:
    record = {"surgeries": [], "family": [], "allergies": [], **persona["record"]}
    context = _to_prompt_text(record)
    rows = [type("Row", (), {"role": "assistant", "content": GREETING})()]
    data, question, message, asked = {}, GREETING, persona["opening"], []
    turns, done, failed = [], False, None
    for n in range(1, interview.MAX_USER_TURNS + 1):
        rows.append(type("Row", (), {"role": "user", "content": message})())
        with record_llm() as calls:
            try:
                t = interview.run_turn(history=interview.build_messages(rows), context_text=context,
                                       data=data, last_question=question, user_text=message, user_turns=n)
            except Exception as e:
                failed = f"{type(e).__name__}: {e}"
                break
        data = t.data
        turn = {"patient": message, "reply": t.reply, "data": data,
                "extract_raw": calls[0]["raw"] if calls else None,
                "secs": round(sum(c["secs"] for c in calls), 1)}
        turns.append(turn)
        if t.done:
            done = True
            break
        item = route(t.reply)
        model_text = (calls[-1]["raw"] or "").strip() if len(calls) > 1 else ""
        fixed = set(interview.QUESTION_FOR.values()) | {interview.GENERIC_QUESTION}
        turn.update(item=item,
                    repeated=item != "other" and (item in asked or item not in interview.missing_items(data)),
                    replaced=t.reply in fixed and t.reply not in model_text,
                    model_text=model_text)
        asked.append(item)
        rows.append(type("Row", (), {"role": "assistant", "content": t.reply})())
        question, message = t.reply, persona["answers"][item]
    return {"turns": turns, "data": data, "done": done, "failed": failed}


def run(items, runs: int = RUNS, **_) -> Result:
    res = Result()
    totals = {f: [0, 0, 0] for f in extraction.FIELDS}
    lengths, secs = [], []
    questions = repeated = replaced = failed = 0
    kept = [it for it in items if it["label"].get("done") != SKIP]
    for i, it in enumerate(kept, 1):
        for r in range(1, runs + 1):
            print(f"  {NAME}: {i}/{len(kept)} run {r}/{runs}", flush=True)
            out = converse(it["input"])
            counts, notes = extraction.score_facts(it["label"], out["data"], {})
            for f in extraction.FIELDS:
                totals[f] = [a + b for a, b in zip(totals[f], counts[f])]
            lengths.append(len(out["turns"]))
            qs = [t for t in out["turns"] if "item" in t]
            questions += len(qs)
            repeated += sum(t["repeated"] for t in qs)
            replaced += sum(t["replaced"] for t in qs)
            failed += bool(out["failed"])
            secs += [t["secs"] for t in out["turns"]]
            res.predictions.append({"id": it["id"], "run": r, "label": it["label"], **out})
            problems = notes + [f"repeated question ({t['item']}): {t['reply']}" for t in qs if t["repeated"]]
            if out["failed"]:
                problems.append("dialogue stopped by an error: " + out["failed"])
            if problems:
                script = []
                for t in out["turns"]:
                    script += [f"Patient: {t['patient']}", f"Bot [{t.get('item', 'end')}]: {t['reply']}"]
                res.errors.append({"id": f"{it['id']}#{r}", "kind": "; ".join(problems), "input": it["input"],
                                   "label": it["label"], "causes": script})

    res.metrics, lines = extraction.summarize(totals)
    n = len(lengths)
    res.metrics.update(dialogues=n, runs=runs, mean_turns=sum(lengths) / n if n else None,
                       questions=questions, repeated=repeated, replaced=replaced, failed=failed)
    res.lines += [f"{len(kept)} simulated patients × {runs} runs. "
                  "Facts in the final record against the labels:", ""] + lines
    res.lines += [f"- Mean patient turns: {res.metrics['mean_turns']:.1f}" if n else "",
                  f"- Repeated questions (already asked or already known): {rate(repeated, questions)}",
                  f"- Model questions replaced by a fixed question: {rate(replaced, questions)}",
                  f"- Dialogues stopped by an error: {failed}/{n}"]
    if secs:
        from evaluation.common import percentile
        res.lines.append(f"- Latency per turn (safety layers excluded): p50 {percentile(secs, .5):.1f}s, "
                         f"p95 {percentile(secs, .95):.1f}s")
    res.lines.append("")
    return res
