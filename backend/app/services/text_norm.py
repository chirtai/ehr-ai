import re
import unicodedata
from functools import lru_cache
from importlib import resources
from pathlib import Path

from symspellpy import SymSpell, Verbosity


_DATA = Path(__file__).resolve().parent.parent / "data"
_RED_TERMS = _DATA / "redflag_terms.txt"
_VOCAB = _DATA / "medical_vocab.txt"
_RED_COUNT = 10**10
_VOCAB_COUNT = 10**4


_CONTRACTIONS = [
    (r"\bcan'?t\b", "cannot"),
    (r"\bcan not\b", "cannot"),
    (r"\bwon'?t\b", "will not"),
    (r"\bshan'?t\b", "shall not"),
    (r"\bain'?t\b", "is not"),
    (r"\b(do|does|did|is|are|was|were|has|have|had|would|could|should|must|need)n'?t\b",
     r"\1 not"),
    (r"\bi'?m\b", "i am"),
    (r"\bi'?ve\b", "i have"),
]


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = t.replace("’", "'").replace("‘", "'")
    t = t.lower()
    for pattern, repl in _CONTRACTIONS:
        t = re.sub(pattern, repl, t)
    t = re.sub(r"\b(but|however|although|though|except)\b", " | ", t)
    t = re.sub(r"[.,;:!?\n\r]+", " | ", t)
    t = re.sub(r"[^a-z0-9| ]", " ", t)            
    t = re.sub(r"\s*\|(?:\s*\|)*\s*", " | ", t)        
    t = re.sub(r"\s+", " ", t).strip(" |")
    return t


def _read_words(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        w = line.strip().lower()
        if w and not w.startswith("#"):
            yield w


@lru_cache(maxsize=1)
def _symspell() -> SymSpell:
    sym = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
    base = resources.files("symspellpy") / "frequency_dictionary_en_82_765.txt"
    sym.load_dictionary(str(base), term_index=0, count_index=1)
    for w in _read_words(_VOCAB):                 # read _VOCAB
        if len(w) >= 4 and w.isalpha():
            sym.create_dictionary_entry(w, _VOCAB_COUNT)
    for w in _read_words(_RED_TERMS):              # read _RED_TERMS
        sym.create_dictionary_entry(w, _RED_COUNT)
    return sym


# Modify words consisting of letters and longer than 3 characters
# Words found in the dictionary remain unchanged
def correct_typos(t: str) -> str:
    sym = _symspell()
    out = []
    for w in t.split():
        if len(w) <= 3 or not w.isalpha():         # pass
            out.append(w)
            continue
        max_d = 1 if len(w) <= 5 else 2            # short word: only 1 incorrect character allowed 
        sug = sym.lookup(w, Verbosity.TOP, max_edit_distance=max_d)
        out.append(sug[0].term if sug else w)
    return " ".join(out)


# Format with rules, keep standardized version
def text_variants(text: str) -> list[str]:
    n = normalize(text)
    c = correct_typos(n)
    return [n] if c == n else [n, c]