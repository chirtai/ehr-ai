import re
import unicodedata
from collections.abc import Iterable

# Removes direct identifiers from text BEFORE it is embedded or stored in the vector database.
# This is de-identification by rules: it lowers risk, it does not make re-identification impossible.

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_LIKE = re.compile(r"\+?\d[\d\s().-]{6,}\d")
_NUM_DATE = re.compile(r"\b\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b")
_MONTHS = ("january|february|march|april|may|june|july|august|september|october|november|december"
           "|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec")
_TEXT_DATE = re.compile(
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MONTHS})\b\.?(?:,?\s+\d{{2,4}})?"
    rf"|\b(?:{_MONTHS})\b\.?\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{2,4}})?", re.I)
_AGE = re.compile(r"\b(\d{1,3})(\s*-?\s*(?:year|yr)s?\s*-?\s*old|\s*yo)\b", re.I)
_WORDS_LINE = re.compile(r"^[ \t]*Reason for visit \(patient['’]s words\):.*$", re.M | re.I)
_WORD = re.compile(r"[^\W\d_]+")


def age_band(age: int) -> int:
    """5-year band floor (0, 5, ... 90). Exact ages are quasi-identifiers; bands are safer."""
    return max(0, min(int(age), 90)) // 5 * 5


def _fold(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def name_tokens(full_name: str) -> set[str]:
    """Words of a name to redact. Tokens shorter than 3 letters are skipped: they are too
    common in ordinary text (a known limitation of rule-based redaction)."""
    return {t for t in _WORD.findall(_fold(full_name)) if len(t) >= 3}


def redact_names(text: str, tokens: Iterable[str]) -> str:
    toks = set(tokens)
    if not toks:
        return text
    return _WORD.sub(lambda m: "[name]" if _fold(m.group()) in toks else m.group(), text)


def drop_patient_words(text: str) -> str:
    """The patient's own words may contain names or places that no rule can find: leave them out."""
    return _WORDS_LINE.sub("", text)


def _age_repl(m: re.Match) -> str:
    n = int(m.group(1))
    if n >= 90:
        return "90+ years old"
    b = age_band(n)
    return f"{b}-{b + 4} years old"


def anonymize(text: str, tokens: Iterable[str] = ()) -> str:
    t = _EMAIL.sub("[email]", text)
    t = _NUM_DATE.sub("[date]", t)
    t = _TEXT_DATE.sub("[date]", t)
    t = _PHONE_LIKE.sub(lambda m: "[number]" if sum(c.isdigit() for c in m.group()) >= 9 else m.group(), t)
    t = _AGE.sub(_age_repl, t)
    return redact_names(t, tokens)
