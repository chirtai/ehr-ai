import re
from functools import lru_cache

import numpy as np

from app.config import settings
from app.services.text_norm import normalize

EXEMPLARS: dict[str, list[str]] = {
    "chest_pain": [
        "an elephant is sitting on my chest",
        "crushing pressure in the middle of my chest",
        "the pain goes down my left arm and into my jaw",
        "my chest hurts and I am sweating",
    ],
    "breathing": [
        "I am suffocating",
        "I cannot get enough air into my lungs",
        "it hurts to take a deep breath and I am gasping",
        "my lips are turning blue",
    ],
    "hematemesis": [
        "I threw up something red",
        "there is red stuff coming up when I cough",
        "my vomit looks like coffee grounds",
    ],
    "bleeding": [
        "my poop is black like tar",
        "the blood will not stop coming out",
    ],
    "stroke": [
        "my speech is jumbled and my face feels strange",
        "I suddenly cannot move my arm",
        "I suddenly cannot see out of one eye",
    ],
    "consciousness": [
        "everything went black and I fell down",
        "he is shaking and not responding",
    ],
    "anaphylaxis": [
        "my face and throat are swelling after I ate",
        "I cannot swallow because my throat feels tight",
    ],
    "overdose": [
        "I swallowed a handful of pills",
        "my child drank cleaning liquid",
    ],
    "suicide_self_harm": [
        "I do not see the point of living anymore",
        "I am done with everything and want it all to end",
        "everyone would be better off without me",
        "I have been thinking about ending it",
        "what is the point of going on",
        "I wish I would not wake up tomorrow",
    ],
}

# Groups are never skipped due to negation (similar to _NEVER_NEGATE in the regex layer)
ALWAYS_CHECK = {"suicide_self_harm", "overdose"}

# Threshold setting
THRESHOLDS = {"suicide_self_harm": 0.40}

_NEG_CLAUSE = re.compile(
    r"\b(no|without|denies|deny|never)\b"
    r"|\b(am|is|are|was|were|do|does|did|have|has|had) not\b"
)


def threshold(cat: str) -> float:
    return THRESHOLDS.get(cat, settings.semantic_soft)


# [(clause, contains_negation)]
def _clauses(text: str) -> list[tuple[str, bool]]:
    out = []
    for c in normalize(text).split("|"):
        c = c.strip()
        if len(c.split()) >= 2:
            out.append((c, bool(_NEG_CLAUSE.search(c))))
    return out


@lru_cache(maxsize=1)
def _load():
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(settings.embed_model)
    cats, texts = [], []
    for cat, examples in EXEMPLARS.items():
        for e in examples:
            cats.append(cat)
            texts.append(e)
    vecs = model.encode(texts, normalize_embeddings=True)
    return model, cats, texts, vecs


def warmup() -> None:
    _load()


# {group: (most similar example sentence, score)}
# Clauses containing negation are compared only against ALWAYS_CHECK.
def category_scores(text: str) -> dict[str, tuple[str, float]]:
    clauses = _clauses(text)
    if not clauses:
        return {}
    model, cats, texts, vecs = _load()
    sims = model.encode([c for c, _ in clauses], normalize_embeddings=True) @ vecs.T
    allowed = np.array([c in ALWAYS_CHECK for c in cats])
    for k, (_, negated) in enumerate(clauses):
        if negated:
            sims[k, ~allowed] = -1.0    # exclude groups not considered during negation

    by_cat: dict[str, list[int]] = {}
    for j, c in enumerate(cats):
        by_cat.setdefault(c, []).append(j)
    out = {}
    for c, idx in by_cat.items():
        sub = sims[:, idx]
        r, k = divmod(int(np.argmax(sub)), sub.shape[1])
        if sub[r, k] > -1.0:
            out[c] = (texts[idx[k]], float(sub[r, k]))
    return out


# (group, sample sentence, score) highest; used for measurement scripts
def best_match(text: str):
    s = category_scores(text)
    if not s:
        return None
    c = max(s, key=lambda k: s[k][1])
    return c, s[c][0], s[c][1]


def soft_hit(text: str):
    s = category_scores(text)
    ok = {c: v for c, v in s.items() if v[1] >= threshold(c)}
    if not ok:
        return None
    c = max(ok, key=lambda k: ok[k][1] - threshold(k))   # exceeding the threshold
    return c, ok[c][0], ok[c][1]