import pytest

from app.services.anonymize import age_band, anonymize, drop_patient_words, name_tokens


def test_age_band():
    assert [age_band(a) for a in (0, 4, 5, 51, 54, 55, 89, 95, 130)] == [0, 0, 5, 50, 50, 55, 85, 90, 90]


@pytest.mark.parametrize("raw,must_not_contain", [
    ("call me on 0900 123 456", "0900"),
    ("mail me@example.com please", "me@example.com"),
    ("seen on 15/01/2024 and 2024-03-02", "2024"),
    ("started on 3 March 2023", "2023"),
    ("on March 3rd, 2023 he fell", "2023"),
    ("ID 079123456789", "079123456789"),
])
def test_identifiers_are_removed(raw, must_not_contain):
    assert must_not_contain not in anonymize(raw)


def test_clinical_numbers_are_kept():
    out = anonymize("BP 128/82, temp 37.1 C, 500 mg three times a day, pain 8/10 for 3 days, appendectomy (2005)")
    for keep in ("128/82", "37.1", "500 mg", "8/10", "3 days", "2005"):
        assert keep in out


@pytest.mark.parametrize("raw,expected", [
    ("a 51-year-old male", "50-54 years old"),
    ("Aged 7 yo girl", "5-9 years old"),
    ("93 years old", "90+ years old"),
])
def test_exact_age_becomes_a_band(raw, expected):
    assert expected in anonymize(raw)


def test_names_are_redacted_with_accents_and_case():
    toks = name_tokens("Nguyễn Văn Đạt")
    out = anonymize("Ask NGUYEN to return. Dat was advised; van Dat too.", toks)
    assert "nguyen" not in out.lower() and "dat" not in out.lower().replace("[name]", "")
    assert out.count("[name]") >= 3


def test_short_name_tokens_are_a_documented_limitation():
    assert name_tokens("Lê Vo") == set()


def test_patient_words_line_is_dropped():
    s = "Reason for visit (patient's words): \"my name is Binh\"\nReported symptoms: ear pain."
    out = drop_patient_words(s)
    assert "Binh" not in out and "ear pain" in out


def test_no_names_means_text_unchanged_apart_from_rules():
    assert anonymize("ear pain for 3 days") == "ear pain for 3 days"
