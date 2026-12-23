"""python -m evaluation.run --check | --lock | --module all [--no-llm] | --score-soap FILE"""
import argparse
import json
import platform
import sys
from datetime import datetime
from pathlib import Path

import requests
import yaml

from app.config import settings
from app.services import llm, llm_safety, semantic_flag
from evaluation import (allergy, anonymize, dialogues, extraction, journeys, query_parse, redflag, retrieval, soap,
                        triage)
from evaluation.common import BACKEND, RESULTS, TESTSET, code_hash, load, sha256

MODULES = {m.NAME: m for m in (redflag, extraction, dialogues, journeys, triage, soap, query_parse, retrieval,
                               allergy, anonymize)}
TITLES = {"redflag": "Emergency detection", "extraction": "Fact extraction", "dialogues": "Intake dialogues",
          "journeys": "Whole patient chats",
          "triage": "Priority and specialty", "soap": "SOAP notes", "query_parse": "Query parsing",
          "retrieval": "Similar-note search", "allergy": "Allergy check", "anonymize": "Anonymization"}


def _texts(testset: Path):
    # A test set may hold only some modules (testset_v2 has only redflag)
    for name, key in (("redflag", "message"), ("extraction", "message"), ("dialogues", "opening")):
        if (testset / f"{name}.yaml").exists():
            for it in load(testset, name):
                yield it["id"], it["input"][key]
    if (testset / "journeys.yaml").exists():
        for it in load(testset, "journeys"):
            for text in (it["input"]["opening"], *it["input"]["answers"].values()):
                yield it["id"], text


def overlaps(testset: Path) -> list[str]:
    """Test sentences that also appear in the development cases, the exemplars or a prompt."""
    from tests import cases
    from app.services import interview
    flat = llm_safety._flat
    seen = {flat(t) for t, _ in cases.POSITIVES + cases.PARAPHRASES} | {flat(t) for t in cases.NEGATIVES}
    seen |= {flat(t) for ex in semantic_flag.EXEMPLARS.values() for t in ex}
    prompts = flat(llm_safety.SYSTEM + " " + interview.SYMPTOM_SYSTEM + " " + interview.DETAIL_SYSTEM)
    out = []
    for iid, text in _texts(testset):
        f = flat(text)
        if f in seen or (len(f.split()) >= 4 and f in prompts):
            out.append(f"{iid}: '{text}'")
    return out


def problems(testset: Path, names) -> dict[str, list[str]]:
    return {n: MODULES[n].check(load(testset, n)) for n in names}


def manifest_path(testset: Path) -> Path:
    return testset / "MANIFEST.json"


def lock(testset: Path, names) -> None:
    path = manifest_path(testset)
    manifest = json.loads(path.read_text()) if path.exists() else {}
    bad = problems(testset, names)
    for n in names:
        if bad[n]:
            print(f"  not locked {n}: found {len(bad[n])} label problems")
            continue
        digest = sha256(testset / f"{n}.yaml")
        if n in manifest and manifest[n]["sha256"] != digest:
            print(f"  WARNING {n}: labels changed since the lock of {manifest[n]['locked_at']}")
            manifest[n].setdefault("previous", []).append(
                {k: manifest[n][k] for k in ("sha256", "locked_at")})
        if manifest.get(n, {}).get("sha256") != digest:
            manifest.setdefault(n, {}).update(sha256=digest, locked_at=datetime.now().isoformat(timespec="seconds"))
        print(f"  locked {n}")
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def ollama(path: str):
    try:
        return requests.get(f"{settings.llm_base_url.rstrip('/')}{path}", timeout=5).json()
    except Exception:
        return None


def environment(testset: Path, use_llm: bool) -> dict:
    env = {
        "time": datetime.now().isoformat(timespec="seconds"), "code_sha256": code_hash(),
        "python": platform.python_version(), "llm_model": settings.llm_model, "safety_model": settings.safety_model,
        "llm_yes_level": settings.llm_yes_level, "llm_uncertain_level": settings.llm_uncertain_level,
        "llm_rule_downgrade": settings.llm_rule_downgrade, "llm_semantic_dismiss": settings.llm_semantic_dismiss,
        "llm_rule_timeout": settings.llm_rule_timeout,
        "llm_num_ctx": settings.llm_num_ctx,
        "semantic_enabled": settings.semantic_enabled, "embed_model": settings.embed_model,
        "semantic_thresholds_effective": {c: semantic_flag.threshold(c) for c in semantic_flag.EXEMPLARS},
        "search_llm_parse": settings.search_llm_parse, "use_llm": use_llm,
        "testset": {p.stem: sha256(p)[:16] for p in sorted(testset.glob("*.yaml"))},
    }
    if use_llm:
        models = (ollama("/api/tags") or {}).get("models", [])
        env["models_on_server"] = {m["name"]: m.get("digest", "")[:12] for m in models}
    return env


def terminology_status() -> str:
    """ICD / drug lookup is not measured; only report whether its data is there."""
    try:
        from sqlalchemy import text

        from app.db.session import SessionLocal
        db = SessionLocal()
        try:
            rows = db.execute(text("SELECT system, count(*) FROM terminology.concept GROUP BY system")).all()
        finally:
            db.close()
        return ("not measured. The DB has " + ", ".join(f"{s}: {n}" for s, n in rows)) \
            if rows else "not measured (empty DB)"
    except Exception as e:
        return f"not measured (cannot read the DB: {type(e).__name__})"


def write_errors(path: Path, results: dict) -> None:
    out = ["# Failed cases (traced automatically)", ""]
    for name, res in results.items():
        out += [f"## {TITLES[name]} ({len(res.errors)})", ""]
        for e in res.errors:
            out.append(f"### {e['id']} — {e['kind']}")
            if e.get("input") is not None:
                out.append(f"- input: `{json.dumps(e['input'], ensure_ascii=False)}`")
            if e.get("label") is not None:
                out.append(f"- label: `{json.dumps(e['label'], ensure_ascii=False)}`")
            out += [f"- {c}" for c in e.get("causes", [])] + [""]
    path.write_text("\n".join(out), encoding="utf-8")


def evaluate(testset: Path, out: Path, names, use_llm: bool, runs: int) -> int:
    bad = problems(testset, names)
    manifest = json.loads(manifest_path(testset).read_text()) if manifest_path(testset).exists() else {}
    skipped, ready = {}, []
    for n in names:
        if bad[n]:
            skipped[n] = f"found {len(bad[n])} label problems"
        elif manifest.get(n, {}).get("sha256") != sha256(testset / f"{n}.yaml"):
            skipped[n] = "not locked, or the file changed after the lock (run --lock)"
        elif MODULES[n].NEEDS_LLM and not use_llm:
            skipped[n] = "needs the LLM (--no-llm was given)"
        else:
            ready.append(n)
    if not ready:
        print("No module can run:", json.dumps(skipped, ensure_ascii=False, indent=2))
        return 1
    if use_llm:
        try:                                              # fail early, and load the model once
            llm.chat(model=settings.llm_model, system="Reply OK.",
                     messages=[{"role": "user", "content": "OK?"}], max_tokens=3)
        except llm.LLMError as e:
            print(f"Ollama does not answer ({e}). Run `docker compose up -d ollama` or use --no-llm.")
            return 1

    out.mkdir(parents=True, exist_ok=False)
    env = environment(testset, use_llm)
    results = {}
    predictions = (out / "predictions.jsonl").open("w", encoding="utf-8")
    for n in ready:
        print(f"== {n}", flush=True)
        res = results[n] = MODULES[n].run(load(testset, n), use_llm=use_llm, runs=runs, out=out)
        for p in res.predictions:
            predictions.write(json.dumps({"module": n, **p}, ensure_ascii=False) + "\n")
        predictions.flush()
        sheet = res.metrics.pop("sheet", None)
        if sheet:
            soap.write_sheet(out / "soap_review.yaml", sheet)
    predictions.close()
    if use_llm:
        ps = (ollama("/api/ps") or {}).get("models", [])
        env["processor"] = {m["name"]: f"{m.get('size_vram', 0) / max(m.get('size', 1), 1):.0%} in VRAM"
                            for m in ps}

    source = testset / "LABEL_SOURCE.md"
    report = ["# Evaluation report", "", *([source.read_text(encoding="utf-8").strip(), ""] if source.exists() else []),
              "```json", json.dumps(env, ensure_ascii=False, indent=2), "```", ""]
    for n in names:
        report += [f"## {TITLES[n]}", ""]
        report += results[n].lines if n in results else [f"**Not measured**: {skipped[n]}.", ""]
    report += ["## ICD / drug lookup", "", terminology_status(), ""]
    (out / "report.md").write_text("\n".join(report), encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(
        {"environment": env, "skipped": skipped, "metrics": {n: r.metrics for n, r in results.items()}},
        ensure_ascii=False, indent=2), encoding="utf-8")
    write_errors(out / "errors.md", results)
    print(f"\nResults: {out}")
    for n, why in skipped.items():
        print(f"  not measured {n}: {why}")
    return 0


def score_soap(sheet_path: Path) -> int:
    sheet = yaml.safe_load(sheet_path.read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (sheet_path.parent / "predictions.jsonl").read_text("utf-8").splitlines()]
    lines = soap.score_review(sheet, [r for r in rows if r["module"] == "soap"])
    (sheet_path.parent / "soap_review_result.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--module", default="all", choices=["all", *MODULES])
    ap.add_argument("--check", action="store_true", help="validate labels, list what is missing")
    ap.add_argument("--lock", action="store_true", help="record the SHA-256 of fully labelled files")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--runs", type=int, default=3, help="repeats for dialogues and soap")
    ap.add_argument("--testset", type=Path, default=TESTSET)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--score-soap", type=Path)
    a = ap.parse_args(argv)
    if a.score_soap:
        return score_soap(a.score_soap)
    names = list(MODULES) if a.module == "all" else [a.module]
    if a.check:
        bad = problems(a.testset, names)
        for n, errs in bad.items():
            print(f"{n}: {'labels complete' if not errs else f'{len(errs)} problems'}")
            for e in errs[:8]:
                print("   ", e)
        dup = overlaps(a.testset)
        print("overlap with development data / prompts:", dup or "none")
        return 1 if any(bad.values()) or dup else 0
    if a.lock:
        lock(a.testset, names)
        return 0
    out = a.out or RESULTS / datetime.now().strftime("%Y%m%d_%H%M%S")
    return evaluate(a.testset, out, names, not a.no_llm, a.runs)


if __name__ == "__main__":
    sys.exit(main())
