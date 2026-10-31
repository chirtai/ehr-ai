import re
import unicodedata

_TAG = re.compile(r"\s*\([^()]*\)\s*$")     # SNOMED semantic tag: "Chest pain (finding)"


def norm_term(s: str, strip_tag: bool = False) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    if strip_tag:
        s = _TAG.sub("", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()