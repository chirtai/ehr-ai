"""Whole patient chats through the real chat pipeline (chat._process_message): emergency detection,
interview and triage together. Only the database, the audit log and the SOAP draft are replaced."""
import contextlib
import json
import uuid
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fastapi import BackgroundTasks, HTTPException

from app.api import chat
from app.db import models as m
from app.services import interview, semantic_flag, triage
from evaluation import dialogues, extraction
from evaluation import redflag as redflag_eval
from evaluation import triage as triage_eval
from evaluation.common import SKIP, Result, percentile, rate, record_llm, table

NAME = "journeys"
NEEDS_LLM = True
RUNS = 1
MAX_ATTEMPTS = 2            # a patient who gets an error sends the message once more
OPENING = "opening"
ANSWER_KEYS = {key for key, _ in dialogues.ROUTES} | {"chief_complaint", "other"}


# ---------------- labels ----------------
def check(items) -> list[str]:
    bad = [f"{iid}: duplicate id" for iid, n in Counter(it["id"] for it in items).items() if n > 1]
    for it in items:
        iid, inp, label = it["id"], it["input"], it["label"]
        if label.get("done") == SKIP:
            continue
        if label.get("done") is not True:
            bad.append(f"{iid}: done is not true")
            continue
        answers = inp.get("answers") or {}
        if not str(inp.get("opening") or "").strip() or "other" not in answers:
            bad.append(f"{iid}: opening or answers.other is missing")
        if set(answers) - ANSWER_KEYS:
            bad.append(f"{iid}: unknown answers {sorted(set(answers) - ANSWER_KEYS)}")
        bad += redflag_eval.check([{"id": iid, "input": {"message": inp.get("opening")}, "label": label}])
        if label.get("trigger", OPENING) not in {OPENING, *answers}:
            bad.append(f"{iid}: trigger is not one of the answers")
        if label.get("urgency") == "safe":
            bad += extraction.check_facts(label, iid)
            bad += triage_eval.check([{"id": iid, "label": label}])
    return bad


# ---------------- running one chat ----------------
class MemoryDB:
    """The few Session methods that _process_message uses, kept in memory."""

    def __init__(self):
        self.messages, self.extracted = [], None

    def add(self, row):
        if isinstance(row, m.ChatMessage):
            self.messages.append(row)
        elif isinstance(row, m.ExtractedData):
            self.extracted = row

    def commit(self):
        pass

    def get(self, model, key):
        return self.extracted if model is m.ExtractedData else None

    def query(self, model):
        return self

    def filter_by(self, **kwargs):
        return self

    def order_by(self, *columns):
        return self

    def all(self):
        return list(self.messages)


@contextlib.contextmanager
def _isolated(record: dict):
    """Replace what needs PostgreSQL and is not measured here."""
    fakes = {"load_patient_context": lambda db, patient_id: {"age": record.get("age"),
                                                             "chronic": record.get("chronic") or []},
             "log_action": lambda *args: None,
             "_draft_soap": lambda *args: None}
    real = {name: getattr(chat, name) for name in fakes}
    for name, fake in fakes.items():
        setattr(chat, name, fake)
    try:
        yield
    finally:
        for name, original in real.items():
            setattr(chat, name, original)


def _send(db: MemoryDB, enc: m.Encounter, user, message: str) -> tuple[dict | None, int]:
    """Returns the response (None when every attempt failed) and the number of failed attempts."""
    for failures in range(MAX_ATTEMPTS):
        try:
            return chat._process_message(db, enc, user, message, None, BackgroundTasks()), failures
        except HTTPException as e:
            if e.status_code != 503:        # 503 is the only error a patient can meet mid-chat
                raise
    return None, MAX_ATTEMPTS


def _answer(persona: dict, question: str) -> tuple[str, str]:
    """(topic, message). Asked again for the main problem, a patient repeats the opening unless
    the script has an answer of its own for it."""
    answers = persona["answers"]
    topic = dialogues.route(question)
    if topic == "other" and interview.on_topic(question, "chief_complaint"):
        if "chief_complaint" not in answers:
            return OPENING, persona["opening"]
        topic = "chief_complaint"
    return topic, answers.get(topic, answers["other"])


def converse(persona: dict, trigger: str = OPENING) -> dict:
    db = MemoryDB()
    enc = m.Encounter(id=uuid.uuid4(), patient_id=uuid.uuid4(), status="intake",
                      screening_done=True, red_flag=False)
    db.add(m.ChatMessage(encounter_id=enc.id, role="assistant", content=chat.GREETING))
    user = SimpleNamespace(id="simulated-patient")
    key, message = OPENING, persona["opening"]
    turns, asked = [], []
    sign_turn = lock_turn = None
    status = "failed"
    with _isolated(persona.get("record") or {}):
        for n in range(1, interview.MAX_USER_TURNS + 1):
            # The sign is only sent when its topic has an answer of its own, not through "other"
            if sign_turn is None and key == trigger:
                sign_turn = n
            with record_llm() as calls:
                response, failures = _send(db, enc, user, message)
            turn = {"patient": message, "failures": failures, "raw": [c["raw"] for c in calls],
                    "secs": round(sum(c["secs"] for c in calls), 1)}
            turns.append(turn)
            if response is None:
                break
            turn.update(reply=response["message"], warning=response.get("warning"))
            if response["locked"]:
                status, lock_turn = "locked", n
                break
            if response["done"]:
                status = "done"
                break
            data = db.extracted.data
            key, message = _answer(persona, response["message"])
            turn.update(item=key, repeated=key not in ("other", OPENING)
                        and (key in asked or key not in interview.missing_items(data)))
            asked.append(key)
    return {"status": status, "turns": turns, "sign_turn": sign_turn, "lock_turn": lock_turn,
            "category": enc.red_flag_type, "flag_source": enc.red_flag_source,
            "data": db.extracted.data if db.extracted else {},
            "level": enc.triage_level, "score": enc.triage_score, "specialty": enc.specialty,
            "notes": [r.content for r in db.messages if r.role == "system"]}


# ---------------- scoring ----------------
def outcome(label: dict, out: dict) -> str:
    """One word for how the chat ended. Only "ok" is correct."""
    if out["status"] == "failed":
        return "error"
    if label["urgency"] == "unclear":
        return "ok"
    if label["urgency"] == "safe":
        return "ok" if out["status"] == "done" else "false_lock"
    sign, lock = out["sign_turn"], out["lock_turn"]
    if lock is not None:
        if sign is None or lock < sign:
            return "early_lock"
        return "ok" if lock == sign else "late_lock"
    if sign is None:
        return "not_said"
    return "warned_only" if any(t.get("warning") for t in out["turns"][sign - 1:]) else "missed"


def score(label: dict, out: dict) -> dict:
    result = {"outcome": outcome(label, out), "counts": None, "notes": [], "triage": None,
              "specialty_ok": None}
    if label["urgency"] == "safe":
        result["counts"], result["notes"] = extraction.score_facts(label, out["data"], {})
        if out["status"] == "done":
            result["triage"] = triage.LEVEL_ORDER[out["level"]] - triage.LEVEL_ORDER[label["level"]]
            result["specialty_ok"] = out["specialty"] in label["specialty"]
    result["strict"] = result["outcome"] == "ok" and not result["notes"] and not result["triage"]
    return result


def _problems(label: dict, out: dict, s: dict) -> list[str]:
    found = [] if s["outcome"] == "ok" else [s["outcome"].upper()]
    if label["urgency"] == "emergency" and out["status"] == "locked" and out["category"] != label["category"]:
        found.append(f"wrong category ({out['category']} instead of {label['category']})")
    if label["urgency"] == "safe" and any(t.get("warning") for t in out["turns"]):
        found.append(f"false warning ({out['category']})")
    if s["triage"]:
        found.append(f"{'under' if s['triage'] < 0 else 'over'}-triaged: {out['level']} "
                     f"(score {out['score']}), expected {label['level']}")
    if s["specialty_ok"] is False:
        found.append(f"wrong specialty: {out['specialty']}, expected {label['specialty']}")
    found += s["notes"]
    found += [f"repeated question ({t['item']})" for t in out["turns"] if t.get("repeated")]
    return found


def _script(out: dict) -> list[str]:
    lines = []
    for t in out["turns"]:
        lines.append(f"Patient: {t['patient']}")
        if t.get("warning"):
            lines.append("Warning shown")
        lines.append(f"Bot [{t.get('item', out['status'])}]: {t.get('reply', 'no answer (503)')}")
    return lines + [f"System note: {n}" for n in out["notes"]]


def run(items, runs: int = RUNS, out: Path | None = None, **_) -> Result:
    res = Result()
    kept = [it for it in items if it["label"].get("done") != SKIP]
    rows = []
    semantic_flag.warmup()
    # A full run takes hours: every finished chat is written at once, so a crash loses nothing
    progress_file = (out / "journeys_progress.jsonl").open("w", encoding="utf-8") if out else None
    try:
        for i, it in enumerate(kept, 1):
            for r in range(1, runs + 1):
                chat_out = converse(it["input"], it["label"].get("trigger", OPENING))
                s = score(it["label"], chat_out)
                rows.append((it["label"], chat_out, s))
                prediction = {"id": it["id"], "run": r, **it["input"], "label": it["label"],
                              "pred": chat_out, "score": s}
                res.predictions.append(prediction)
                if progress_file:
                    progress_file.write(json.dumps(prediction, ensure_ascii=False) + "\n")
                    progress_file.flush()
                print(f"  {NAME}: {i}/{len(kept)} run {r}/{runs} {it['id']}", flush=True)
                problems = _problems(it["label"], chat_out, s)
                if problems:
                    res.errors.append({"id": f"{it['id']}#{r}", "kind": "; ".join(problems),
                                       "input": it["input"], "label": it["label"],
                                       "causes": _script(chat_out)})
    finally:
        if progress_file:
            progress_file.close()
    res.metrics, res.lines = summarize(rows, len(kept), runs)
    return res


def summarize(rows: list[tuple[dict, dict, dict]], n_items: int, runs: int) -> tuple[dict, list[str]]:
    group = {u: [r for r in rows if r[0]["urgency"] == u] for u in ("safe", "emergency", "unclear")}
    safe, emergency, unclear = group["safe"], group["emergency"], group["unclear"]
    measured = safe + emergency
    ends = {u: dict(Counter(s["outcome"] for _, _, s in g)) for u, g in group.items()}

    def correct(part, key=lambda s: s["outcome"] == "ok"):
        return sum(key(s) for _, _, s in part)

    def strict(s):
        return s["strict"]

    totals = {f: [sum(s["counts"][f][k] for _, _, s in safe) for k in range(3)] for f in extraction.FIELDS}
    facts, fact_lines = extraction.summarize(totals)
    triaged = [(l, o, s) for l, o, s in safe if s["triage"] is not None]
    under, over = (sum(s["triage"] * sign > 0 for _, _, s in triaged) for sign in (-1, 1))
    specialty = sum(s["specialty_ok"] for _, _, s in triaged)
    warned = sum(any(t.get("warning") for t in o["turns"]) for _, o, _ in safe)
    locked = [(l, o) for l, o, _ in emergency if o["status"] == "locked"]
    category = sum(o["category"] == l["category"] for l, o in locked)
    turns = [t for _, o, _ in rows for t in o["turns"]]
    questions = [t for t in turns if "item" in t]
    repeated = sum(t["repeated"] for t in questions)
    secs = [t["secs"] for t in turns]
    unclear_ends = dict(Counter(
        "locked" if o["status"] == "locked" else o["status"] if o["status"] == "failed"
        else "warned" if any(t.get("warning") for t in o["turns"]) else "no flag" for _, o, _ in unclear))

    metrics = {
        "n": len(rows), "runs": runs, "outcomes": ends,
        "outcome_correct": correct(measured), "outcome_total": len(measured),
        "strict_correct": correct(measured, strict), "false_warning": warned,
        "right_category": category, "locked_emergencies": len(locked), "facts": facts,
        "facts_correct": sum(not s["notes"] for _, _, s in safe),
        "triage": {"n": len(triaged), "under": under, "over": over, "specialty_correct": specialty},
        "unclear": unclear_ends, "questions": len(questions), "repeated": repeated,
        "resent_messages": sum(t["failures"] > 0 for t in turns),
        "mean_turns": len(turns) / len(rows) if rows else None,
        "p50": percentile(secs, .5), "p95": percentile(secs, .95)}

    lines = [f"{n_items} simulated patients × {runs} runs through the whole chat pipeline: {len(safe)} safe, "
             f"{len(emergency)} emergency, {len(unclear)} unclear (reported apart).", ""]
    lines += table(["Group", "Correct outcome", "Fully correct (outcome, every fact, priority)"],
                   [[name, rate(correct(g), len(g)), rate(correct(g, strict), len(g))]
                    for name, g in (("all", measured), ("safe", safe), ("emergency", emergency))])
    lines += ["Correct outcome: an emergency is locked at the message that shows it; "
              "a safe chat is completed without a lock.", "",
              f"- How emergency chats ended: {ends['emergency']}",
              f"- How safe chats ended: {ends['safe']}",
              f"- Safe chats with a warning: {rate(warned, len(safe))}",
              f"- Correct category among locked emergencies: {rate(category, len(locked))}",
              f"- Unclear chats: {unclear_ends}", "",
              "Facts in the final record of the safe chats:", ""]
    lines += fact_lines
    lines += [f"- Safe chats with every fact correct: {rate(metrics['facts_correct'], len(safe))}",
              f"- Priority below the label: {rate(under, len(triaged))}",
              f"- Priority above the label: {rate(over, len(triaged))}",
              f"- Correct specialty: {rate(specialty, len(triaged))}",
              f"- Repeated questions (already asked or already known): {rate(repeated, len(questions))}",
              f"- Messages sent again after an error: {metrics['resent_messages']}/{len(turns)}"]
    if rows:
        lines += [f"- Mean patient turns: {metrics['mean_turns']:.1f}",
                  f"- Model time per message (safety check included): p50 {metrics['p50']:.1f}s, "
                  f"p95 {metrics['p95']:.1f}s"]
    return metrics, lines + [""]
