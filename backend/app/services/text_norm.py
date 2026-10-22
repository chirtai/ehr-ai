import re
import unicodedata

_CONTRACTIONS = [
    (r"\bcan'?t\b", "cannot"),
    (r"\bcan not\b", "cannot"),
    (r"\bwon'?t\b", "will not"),
    (r"\bdon'?t\b", "do not"),
    (r"\bdoesn'?t\b", "does not"),
    (r"\bdidn'?t\b", "did not"),
    (r"\bisn'?t\b", "is not"),
    (r"\bwasn'?t\b", "was not"),
    (r"\bhaven'?t\b", "have not"),
    (r"\bhasn'?t\b", "has not"),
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
    t = re.sub(r"[^a-z0-9| ]", " ", t)                  # ký tự còn lại -> khoảng trắng
    t = re.sub(r"\s*\|(?:\s*\|)*\s*", " | ", t)         # gộp ranh giới liên tiếp
    t = re.sub(r"\s+", " ", t).strip(" |")
    return t