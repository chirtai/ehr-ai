import pytest

from app.services.text_norm import correct_typos, normalize, text_variants

CORRECTIONS = [
    ("shortnes of breth", "shortness of breath"),
    ("vomitting blood", "vomiting blood"),
    ("pain in my chesst", "pain in my chest"),
    ("bleding wont stop", "bleeding will not stop"),
]

KEEP_AS_IS = [
    "vomiting food",
    "i have a headache",
    "my blood test was normal",
    "i feel dizzy",
]

CONTRACTION_FORMS = [
    ("I can't breathe", "i cannot breathe"),
    ("i cant breathe", "i cannot breathe"),
    ("I can’t breathe", "i cannot breathe"),
    ("I wouldn't say so", "i would not say so"),
    ("they aren't here", "they are not here"),
    ("I wasn't sleeping", "i was not sleeping"),
    ("i couldnt move", "i could not move"),
]


@pytest.mark.parametrize("raw,expected", CORRECTIONS)
def test_typos_corrected(raw, expected):
    assert correct_typos(normalize(raw)) == expected


@pytest.mark.parametrize("raw", KEEP_AS_IS)
def test_valid_text_untouched(raw):
    n = normalize(raw)
    assert correct_typos(n) == n


@pytest.mark.parametrize("raw,expected", CONTRACTION_FORMS)
def test_contractions(raw, expected):
    assert normalize(raw) == expected
