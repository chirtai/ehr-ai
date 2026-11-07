import json
import re
import zlib
from datetime import datetime, timezone

import pytest
from qdrant_client import QdrantClient

from app.config import settings
from app.services import llm, vector
from app.services.vector import NoteInputs, SearchFilters
from tests.fakes import ScriptedChat

DIM = 64


def fake_embed(texts, kind):
    """Bag-of-words hashing: same words -> close vectors. Enough to test ranking and filters offline."""
    out = []
    for t in texts:
        v = [0.0] * DIM
        for w in re.findall(r"[a-z0-9]+", t.lower()):
            v[zlib.crc32(w.encode()) % DIM] += 1.0
        n = sum(x * x for x in v) ** 0.5 or 1.0
        out.append([x / n for x in v])
    return out


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "qdrant_collection", "test_notes")
    monkeypatch.setattr(vector, "embed", fake_embed)
    return QdrantClient(":memory:")


def note(i, age, sex, spec, symptoms, dx, drugs, allergies=(), names=("Tran Binh",), plan="Review in a week."):
    return NoteInputs(
        encounter_id=f"00000000-0000-0000-0000-{i:012d}", age=age, sex=sex, specialty=spec,
        soap={"S": f"Reason for visit (patient's words): \"my name is Binh\"\nReported symptoms: {symptoms}. "
                   f"Per chart: {age}-year-old.", "O": "Temp 37 C", "A": dx[0][1] if dx else "", "P": plan},
        diagnoses=dx, prescriptions=[{"drug": d, "ingredients": []} for d in drugs],
        allergies=list(allergies), names=list(names), signed_at=datetime(2026, 10, 5, tzinfo=timezone.utc))


CASES = [
    note(1, 56, "M", "ent", "ear pain and rash after amoxicillin", [("H66.9", "Otitis media, unspecified")],
         ["azithromycin 250 mg"], allergies=["Amoxicillin"], plan="Advise Binh to return."),
    note(2, 63, "M", "ent", "ear pain, fluid from ear", [("H66.9", "Otitis media, unspecified")], ["amoxicillin 500 mg"]),
    note(3, 34, "M", "ent", "rash after amoxicillin", [("H66.9", "Otitis media, unspecified")],
         ["azithromycin"], allergies=["Amoxicillin"]),
    note(4, 58, "F", "ent", "rash after amoxicillin", [("H66.9", "Otitis media, unspecified")],
         ["azithromycin"], allergies=["Amoxicillin"]),
    note(5, 61, "M", "cardiology", "chest pressure and sweating", [("R07.4", "Chest pain, unspecified")], ["aspirin 300 mg"]),
    note(6, 47, "F", "respiratory", "cough for two weeks", [("J45.9", "Asthma, unspecified")], ["salbutamol"]),
]


def index_all(client):
    for c in CASES:
        vector.index_inputs(c, client)


def ids(hits):
    return sorted(int(h["encounter_id"][-3:]) for h in hits)


# ---------- what is stored ----------
def test_document_and_payload_are_anonymous():
    c = CASES[0]
    doc = vector.build_document(c)
    assert "Binh" not in doc and "my name is" not in doc and "56-year" not in doc
    assert "55-59 years old" in doc
    p = vector.build_payload(c, doc)
    assert p["age_band"] == 55 and p["sex"] == "M" and p["icd10_cat"] == ["H66"]
    assert "azithromycin" in p["drugs"] and "macrolide" in p["drugs"]
    assert "amoxicillin" in p["allergy_drugs"] and "penicillin" in p["allergy_drugs"]
    assert "Binh" not in json.dumps(p) and "name" not in "".join(p.keys())


def test_brand_names_share_one_key():
    assert "paracetamol" in vector.drug_keys("Panadol 500mg")
    assert "paracetamol" in vector.drug_keys("acetaminophen")
    assert "nsaid" in vector.drug_keys("ibuprofen")
    assert vector.drug_keys("amoxicillin", for_query=True) == ["amoxicillin"]
    assert "penicillin" in vector.drug_keys("penicillin-class drugs", for_query=True)


# ---------- index and search ----------
def test_search_without_index_returns_nothing(client):
    assert vector.search(SearchFilters(text="ear pain"), client=client) == []


def test_filters_are_applied(client):
    index_all(client)
    s = lambda **kw: ids(vector.search(SearchFilters(text="patient", **kw), limit=20, client=client))  # noqa: E731
    assert s() == [1, 2, 3, 4, 5, 6]
    assert s(sex="M") == [1, 2, 3, 5]
    assert s(sex="M", min_age=51) == [1, 2, 5]
    assert s(max_age=40) == [3]
    assert s(specialty="cardiology") == [5]
    assert s(icd10=["R07.4"]) == [5] and s(icd10=["R07"]) == [5] and s(icd10=["H66"]) == [1, 2, 3, 4]
    assert s(drugs=["amoxicillin"]) == [1, 2, 3, 4]        # prescribed (2) OR recorded allergy (1, 3, 4)
    assert s(drugs=["azithromycin"]) == [1, 3, 4]
    assert s(sex="M", min_age=51, drugs=["amoxicillin"]) == [1, 2]
    assert s(sex="M", icd10=["Z99"]) == []


def test_the_headline_query_end_to_end(client):
    index_all(client)
    f = vector.parse_query("male patients over 50 with adverse reaction to amoxicillin")
    hits = vector.search(f, client=client)
    assert ids(hits) == [1, 2]
    assert ids(hits[:1]) == [1]                                # the rash/allergy note ranks first
    assert all(h["sex"] == "M" and h["age_band"] >= 50 for h in hits)
    assert all("Binh" not in (h["snippet"] or "") for h in hits)


def test_reindexing_the_same_note_does_not_duplicate(client):
    vector.index_inputs(CASES[0], client)
    vector.index_inputs(CASES[0], client)
    assert client.count("test_notes").count == 1


def test_model_change_is_detected(client, monkeypatch):
    vector.index_inputs(CASES[0], client)
    monkeypatch.setattr(vector, "embed", lambda texts, kind: [[0.1] * 32 for _ in texts])
    with pytest.raises(RuntimeError, match="reindex --rebuild"):
        vector.index_inputs(CASES[1], client)


def test_min_score_hides_weak_matches(client, monkeypatch):
    index_all(client)
    monkeypatch.setattr(settings, "search_min_score", 0.999)
    assert vector.search(SearchFilters(text="completely unrelated words"), client=client) == []


# ---------- understanding the query ----------
@pytest.mark.parametrize("q,expect", [
    ("male patients over 50", dict(sex="M", min_age=51)),
    ("women under 30", dict(sex="F", max_age=29)),
    ("patients between 40 and 60", dict(min_age=40, max_age=60)),
    ("aged 70 with chest pain", dict(min_age=70, max_age=70)),
    ("65+ with asthma", dict(min_age=65)),
    ("a 45-year-old man", dict(sex="M", min_age=45, max_age=45)),
    ("diagnosis R07.4 or E11", dict(icd10=["E11", "R07.4"])),
    ("allergic to Panadol", dict(drugs=["paracetamol"])),
    ("ent cases with penicillin", dict(specialty="ent", drugs=["penicillin"])),
    ("men and women with fever", dict(sex=None)),
])
def test_rule_parsing(q, expect):
    f = vector.parse_query(q)
    for k, v in expect.items():
        assert getattr(f, k) == v, (q, k, getattr(f, k))


@pytest.mark.parametrize("q", ["more than 500 mg of ibuprofen", "over 200 days", "take 5 tablets", "e.g. over 300"])
def test_numbers_that_are_not_ages_are_ignored(q):
    f = vector.parse_query(q)
    assert f.min_age is None and f.max_age is None


def test_llm_only_fills_gaps(monkeypatch):
    out = json.dumps({"sex": "F", "min_age": 20, "max_age": None, "icd10": ["j45.9", "nonsense"], "drugs": ["Augmentin"]})
    monkeypatch.setattr(llm, "chat", ScriptedChat(out))
    f = vector.parse_query("male patients over 50", use_llm=True)
    assert f.sex == "M" and f.min_age == 51                     # rules win
    assert f.icd10 == ["J45.9"] and f.drugs == ["amoxicillin"]  # gaps filled, codes validated


@pytest.mark.parametrize("bad", ["not json", "", '{"sex": "X"}', '{"min_age": 999}'])
def test_llm_garbage_is_ignored(monkeypatch, bad):
    monkeypatch.setattr(llm, "chat", ScriptedChat(bad))
    assert vector.parse_query("men over 50", use_llm=True).min_age == 51


def test_llm_error_is_ignored(monkeypatch):
    monkeypatch.setattr(llm, "chat", ScriptedChat(RuntimeError("down")))
    assert vector.parse_query("men over 50", use_llm=True).sex == "M"


def test_describe_hides_empty_filters_and_the_raw_text():
    d = vector.describe(vector.parse_query("male over 50 amoxicillin"))
    assert d == {"min_age": 51, "sex": "M", "drugs": ["amoxicillin"]}
