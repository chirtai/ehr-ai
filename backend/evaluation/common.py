import contextlib
import hashlib
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.services import llm

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
TESTSET = HERE / "testset"
RESULTS = HERE / "results"
SKIP = "skip"


@dataclass
class Result:
    metrics: dict = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)          # markdown for report.md
    predictions: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)        # {"id", "kind", "input", "causes": [...]}


def load(testset: Path, name: str):
    # A file holding only comments parses to None: treat it as an empty list
    return yaml.safe_load((testset / f"{name}.yaml").read_text(encoding="utf-8")) or []


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_hash() -> str:
    """Identifies the application code that was measured (the project is not a git repository)."""
    h = hashlib.sha256()
    for p in sorted((BACKEND / "app").rglob("*.py")):
        h.update(str(p.relative_to(BACKEND)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


# ---------------- numbers ----------------
def wilson(x: int, n: int) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    z = 1.959964
    p = x / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def rate(x: int, n: int) -> str:
    if n == 0:
        return "n/a (0 ca)"
    lo, hi = wilson(x, n)
    return f"{x}/{n} = {x / n:.0%} [{lo:.0%}–{hi:.0%}]"


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if tp + fp + fn else None)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f}


def num(v) -> str:
    return "n/a" if v is None else f"{v:.2f}"


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))]


def table(header: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out + [""]


# ---------------- keyword matching (no LLM judge) ----------------
def has_any(text: str, keywords) -> bool:
    """A keyword matches at the START of a word ("head" matches "headache"). A number must be a
    whole number ("3" does not match "13" or "30")."""
    t = str(text or "").lower()
    for k in keywords:
        k = str(k).lower().strip()
        if not k:
            continue
        tail = r"(?!\d)" if k[-1].isdigit() else ""
        if re.search(rf"(?<![a-z0-9]){re.escape(k)}{tail}", t):
            return True
    return False


# ---------------- recording the model calls ----------------
@contextlib.contextmanager
def record_llm():
    """Wrap llm.chat (every module calls it through the module attribute) to keep raw outputs."""
    calls: list[dict] = []
    real = llm.chat

    def spy(**kwargs):
        started = time.monotonic()
        entry = {"model": kwargs.get("model"), "raw": None, "error": None}
        try:
            entry["raw"] = real(**kwargs)
            return entry["raw"]
        except Exception as e:
            entry["error"] = f"{type(e).__name__}: {e}"
            raise
        finally:
            entry["secs"] = round(time.monotonic() - started, 2)
            calls.append(entry)

    llm.chat = spy
    try:
        yield calls
    finally:
        llm.chat = real


def progress(name: str, i: int, n: int) -> None:
    if i == n or i % 10 == 0:
        print(f"  {name}: {i}/{n}", flush=True)
