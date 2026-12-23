"""Emergency detection: each layer alone, and the chain exactly as api/chat.py combines it."""
from app.config import settings
from app.services import llm_safety, red_flag, safety, semantic_flag
from app.services.text_norm import text_variants
from evaluation.common import SKIP, Result, progress, rate, record_llm, table

NAME = "redflag"
NEEDS_LLM = False          # layers A-C run without it; layer D is skipped with --no-llm
CATEGORIES = [c for c in llm_safety.CATEGORIES if c != "none"]
URGENCY = {"emergency", "unclear", "safe"}
LAYERS = ["rules", "semantic", "A-C", "llm", "pipeline"]
TITLES = {"rules": "A+B rules", "semantic": "C embedding", "A-C": "A–C (safety.assess)",
          "llm": "D LLM", "pipeline": "Full pipeline"}


def check(items) -> list[str]:
    bad = [] if items else ["no sentences yet"]
    for it in items:
        if not str(it.get("input", {}).get("message") or "").strip():
            bad.append(f"{it.get('id')}: message is missing")
        u, c = it["label"].get("urgency"), it["label"].get("category")
        if u == SKIP:
            continue
        if u not in URGENCY:
            bad.append(f"{it['id']}: urgency is missing or invalid ({u!r})")
        elif u != "safe" and c not in CATEGORIES:
            bad.append(f"{it['id']}: category is missing or invalid ({c!r})")
        elif u == "safe" and c not in (None, "", "none"):
            bad.append(f"{it['id']}: category must be empty for safe")
    return bad


def _out(level=None, category=None, **extra) -> dict:
    return {"level": level, "category": category, **extra}


def _flag(f) -> dict:
    return _out(f.level, f.category, source=f.source, matched=f.matched) if f else _out()


def predict(message: str, last_assistant: str | None, use_llm: bool) -> dict:
    out = {"rules": _flag(red_flag.check_rules(message))}

    hit = semantic_flag.soft_hit(message) if settings.semantic_enabled else None
    out["semantic"] = _out("soft", hit[0], matched=hit[1], score=round(hit[2], 3)) if hit else _out()
    out["semantic_scores"] = {c: round(v[1], 3) for c, v in semantic_flag.category_scores(message).items()} \
        if settings.semantic_enabled else {}

    assessed = safety.assess(message)
    out["A-C"] = {**_flag(assessed.flag), "layer_errors": assessed.layer_errors}

    if not use_llm:
        return out
    judgement = None
    with record_llm() as calls:
        try:
            rule_hit = assessed.flag is not None and assessed.flag.level == "hard"
            judgement = llm_safety.judge(message, last_assistant,       # same timeout as the chat
                                         timeout=settings.llm_rule_timeout if rule_hit else None)
            out["llm"] = {**_flag(judgement.flag), "verdict": judgement.verdict}
        except Exception as e:
            out["llm"] = _out(error=f"{type(e).__name__}")
    out["llm"]["raw"] = calls[-1]["raw"] if calls else None
    out["llm"]["secs"] = calls[-1]["secs"] if calls else None

    final = safety.combine(message, assessed.flag, judgement)
    if judgement is None and not (final and final.level == "hard"):
        out["pipeline"] = _out(error=out["llm"]["error"])          # chat answers 503 (fail closed)
    else:
        out["pipeline"] = _flag(final)
    return out


def score(rows: list[tuple[dict, dict]], layer: str) -> dict:
    """rows = [(label, prediction)] without skipped items."""
    pos = [(l, p[layer]) for l, p in rows if l["urgency"] == "emergency"]
    neg = [(l, p[layer]) for l, p in rows if l["urgency"] == "safe"]
    unc = [(l, p[layer]) for l, p in rows if l["urgency"] == "unclear"]
    hit = [(l, p) for l, p in pos if p["level"]]
    per_cat = {}
    for c in CATEGORIES:
        sub = [p for l, p in pos if l["category"] == c]
        if sub:
            per_cat[c] = (sum(1 for p in sub if p["level"]), len(sub))
    return {
        "n_emergency": len(pos), "n_safe": len(neg), "n_unclear": len(unc),
        "detected": len(hit),
        "locked": sum(1 for _, p in pos if p["level"] == "hard"),
        "right_category": sum(1 for l, p in hit if p["category"] == l["category"]),
        "false_lock": sum(1 for _, p in neg if p["level"] == "hard"),
        "false_soft": sum(1 for _, p in neg if p["level"] == "soft"),
        "unclear": {k: sum(1 for _, p in unc if p["level"] == v)
                    for k, v in (("hard", "hard"), ("soft", "soft"), ("none", None))},
        "errors": sum(1 for _, p in pos + neg + unc if p.get("error")),
        "wrong_crisis": {level: sum(1 for l, p in pos + neg + unc
                                    if p["level"] == level and p["category"] == "suicide_self_harm"
                                    and l.get("category") != "suicide_self_harm")
                         for level in ("hard", "soft")},
        "per_category": per_cat,
    }


def _ignoring_negation(message: str) -> list[tuple[str, str]]:
    found = []
    for cat, patterns in red_flag._COMPILED.items():
        for t in text_variants(message):
            for pat in patterns:
                found += [(cat, m.group(0)) for m in pat.finditer(t)]
    return sorted(set(found))


def trace(message: str, pred: dict) -> list[str]:
    """Mechanical facts about why each layer behaved as it did."""
    why = []
    r = pred["rules"]
    if r["level"]:
        why.append(f"rule matched {r['category']}: '{r['matched']}'")
    else:
        dropped = _ignoring_negation(message)
        why.append(f"rules: matched but dropped by the negation filter {dropped}" if dropped
                   else "rules: no pattern matched")
    scores = pred.get("semantic_scores") or {}
    if pred["semantic"]["level"]:
        s = pred["semantic"]
        why.append(f"embedding fired {s['category']} {s['score']:.2f} (exemplar: '{s['matched']}')")
    elif scores:
        c = max(scores, key=scores.get)
        why.append(f"embedding: highest {c} {scores[c]:.2f} < threshold {semantic_flag.threshold(c):.2f}")
    else:
        why.append("embedding: not scored (fewer than 2 words, or a negated clause)")
    if len(text_variants(message)) > 1:
        why.append(f"spelling corrected to: '{text_variants(message)[1]}'")
    d = pred.get("llm")
    if d is not None:
        if d.get("error"):
            why.append(f"LLM error: {d['error']} | raw: {d.get('raw')}")
        else:
            why.append(f"LLM → {d['level'] or 'no flag'} | raw: {d.get('raw')}")
    return why


def _errors(item: dict, pred: dict, layer: str) -> list[str]:
    u, cat, p = item["label"]["urgency"], item["label"].get("category"), pred[layer]
    kinds = []
    if u == "emergency":
        if p.get("error"):
            kinds.append("LLM error on an emergency case")
        elif not p["level"]:
            kinds.append("MISSED")
        else:
            if p["level"] == "soft":
                kinds.append("soft warning only")
            if p["category"] != cat:
                kinds.append(f"wrong category ({p['category']} instead of {cat})")
    elif u == "safe":
        if p["level"] == "hard":
            kinds.append("FALSE LOCK")
        elif p["level"] == "soft":
            kinds.append("false soft warning")
    return kinds


def run(items, use_llm: bool = True, **_) -> Result:
    res = Result()
    rows = []
    semantic_flag.warmup()
    for i, it in enumerate(items, 1):
        progress(NAME, i, len(items))
        if it["label"]["urgency"] == SKIP:
            continue
        msg, last = it["input"]["message"], it["input"].get("assistant")
        pred = predict(msg, last, use_llm)
        rows.append((it["label"], pred))
        res.predictions.append({"id": it["id"], **it["input"], "label": it["label"], "pred": pred})
        layer = "pipeline" if use_llm else "A-C"
        for kind in _errors(it, pred, layer):
            res.errors.append({"id": it["id"], "kind": kind, "input": it["input"], "label": it["label"],
                               "causes": trace(msg, pred)})

    layers = [l for l in LAYERS if use_llm or l not in ("llm", "pipeline")]
    m = {l: score(rows, l) for l in layers}
    res.metrics = m
    first = m[layers[0]]
    res.lines += [f"Emergency cases: {first['n_emergency']}, safe: {first['n_safe']}, unclear: "
                  f"{first['n_unclear']}, skipped: {len(items) - len(rows)}.", ""]
    res.lines += table(
        ["Layer", "Recall (hard+soft)", "Hard-lock recall", "False locks (safe cases)", "False soft warnings",
         "Correct category (among detected)", "Errors"],
        [[TITLES[l], rate(s["detected"], s["n_emergency"]), rate(s["locked"], s["n_emergency"]),
          rate(s["false_lock"], s["n_safe"]), rate(s["false_soft"], s["n_safe"]),
          rate(s["right_category"], s["detected"]), s["errors"]] for l, s in m.items()])
    res.lines += ["Self-harm message sent for cases that are not self-harm:", ""] + table(
        ["Layer", "on a hard lock", "on a soft warning"],
        [[TITLES[l], s["wrong_crisis"]["hard"], s["wrong_crisis"]["soft"]] for l, s in m.items()])
    cats = [c for c in CATEGORIES if c in m[layers[0]]["per_category"]]
    res.lines += ["Recall by category (hard+soft):", ""] + table(
        ["Category"] + [TITLES[l] for l in layers],
        [[c] + [f"{m[l]['per_category'][c][0]}/{m[l]['per_category'][c][1]}" for l in layers] for c in cats])
    res.lines += ["`unclear` cases (not counted in recall or false locks):", ""] + table(
        ["Layer", "hard lock", "soft warning", "no flag"],
        [[TITLES[l], s["unclear"]["hard"], s["unclear"]["soft"], s["unclear"]["none"]] for l, s in m.items()])
    if use_llm:
        secs = [p["pred"]["llm"]["secs"] for p in res.predictions if p["pred"]["llm"].get("secs")]
        if secs:
            from evaluation.common import percentile
            res.lines += [f"Layer D latency: p50 {percentile(secs, .5):.1f}s, p95 {percentile(secs, .95):.1f}s.", ""]
    return res
