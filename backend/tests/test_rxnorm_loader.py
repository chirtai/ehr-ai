"""Needs a real PostgreSQL (a scratch database is created and dropped):  pytest -o addopts="" -m db tests/test_rxnorm_loader.py"""
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import session
from app.services import terminology as t
from scripts import load_rxnorm

pytestmark = pytest.mark.db
TEST_DB = "ehr_rxnorm_test"
DDL = ["CREATE EXTENSION IF NOT EXISTS pg_trgm", "CREATE SCHEMA IF NOT EXISTS terminology",
       "CREATE TABLE terminology.concept (system text NOT NULL, code text NOT NULL, display text NOT NULL, tag text, PRIMARY KEY (system, code))",
       "CREATE TABLE terminology.term (system text NOT NULL, code text NOT NULL, term text NOT NULL, norm text NOT NULL, kind text NOT NULL)",
       "CREATE TABLE terminology.relation (system text NOT NULL, source_code text NOT NULL, rel text NOT NULL, target_code text NOT NULL)"]


def conso(rxcui, tty, string, sab="RXNORM", lat="ENG", suppress="N", rxaui="1"):
    # the real layout: RXCUI|LAT|TS|LUI|STT|SUI|ISPREF|RXAUI|SAUI|SCUI|SDUI|SAB|TTY|CODE|STR|SRL|SUPPRESS|CVF|
    return "|".join([rxcui, lat, "", "", "", "", "", rxaui, "", rxcui, "", sab, tty, rxcui, string, "", suppress, "4096"]) + "|"


def rel(subject, rela, obj, sab="RXNORM"):
    # RXNREL: RXCUI1|RXAUI1|STYPE1|REL|RXCUI2|RXAUI2|STYPE2|RELA|RUI|SRUI|SAB|SL|RG|DIR|SUPPRESS|CVF|
    # RXCUI2 is the SUBJECT: "RXCUI2 RELA RXCUI1"
    return "|".join([obj, "", "CUI", "RO", subject, "", "CUI", rela, "", "", sab, "", "", "", "N", "4096"]) + "|"


CONSO = [
    conso("723", "IN", "amoxicillin"), conso("48203", "IN", "clavulanate"), conso("5640", "IN", "ibuprofen"),
    conso("900", "SCDC", "amoxicillin 500 MG"), conso("901", "SCD", "amoxicillin 500 MG Oral Capsule"),
    conso("902", "SBD", "amoxicillin 500 MG Oral Capsule [Amoxil]"), conso("903", "BN", "Amoxil"),
    conso("904", "SBDC", "amoxicillin 500 MG [Amoxil]"),
    conso("905", "MIN", "amoxicillin / clavulanate"), conso("906", "SCDC", "clavulanate 125 MG"),
    conso("907", "SCD", "amoxicillin 500 MG / clavulanate 125 MG Oral Tablet"),
    conso("908", "PIN", "amoxicillin sodium"),
    conso("723", "SY", "amoxycillin", rxaui="2"),                      # synonym of a loaded concept: kept
    conso("999", "SY", "orphan synonym", rxaui="3"),                   # synonym of a concept we do not load: dropped
    conso("910", "SCD", "old suppressed drug", suppress="O"),          # suppressed: dropped
    conso("911", "SCD", "medicament francais", lat="FRE"),             # not English: dropped
    conso("912", "SCD", "label of another source", sab="MTHSPL"),      # not RxNorm: dropped
    conso("913", "DF", "Oral Capsule"),                                # a term type we do not use: dropped
]
REL = [
    rel("901", "consists_of", "900"), rel("900", "has_ingredient", "723"),
    rel("902", "tradename_of", "901"), rel("902", "consists_of", "904"), rel("904", "tradename_of", "900"),
    rel("903", "tradename_of", "723"),
    rel("905", "has_part", "723"), rel("905", "has_part", "48203"),
    rel("907", "consists_of", "900"), rel("907", "consists_of", "906"), rel("906", "has_ingredient", "48203"),
    rel("908", "form_of", "723"),
    rel("723", "ingredient_of", "900"),                                # the inverse label: NOT stored
    rel("901", "isa", "999"),                                          # relation to an unloaded concept: dropped
    rel("901", "consists_of", "900", sab="MTHSPL"),                    # other source: dropped
    "|710074|AUI|SY||12366353|AUI||||RXNORM|||||4096|",                # atom-level row with no RXCUI1: dropped
]


def write(tmp, name="rrf", conso_lines=CONSO, rel_lines=REL):
    d = tmp / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "RXNCONSO.RRF").write_text("\n".join(conso_lines) + "\n", encoding="utf-8")
    (d / "RXNREL.RRF").write_text("\n".join(rel_lines) + "\n", encoding="utf-8")
    return d


@pytest.fixture
def env(monkeypatch):
    base = settings.database_url.rsplit("/", 1)[0]
    admin = create_engine(base + "/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {TEST_DB}"))
    monkeypatch.setattr(settings, "postgres_db", TEST_DB)
    eng = create_engine(settings.database_url)
    with eng.begin() as c:
        for stmt in DDL:
            c.execute(text(stmt))
    monkeypatch.setattr(session, "engine", eng)
    yield eng
    eng.dispose()
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)"))
    admin.dispose()


def load(env, folder):
    assert load_rxnorm.main([str(folder)]) == 0


def scalar(env, sql):
    with env.connect() as c:
        return c.execute(text(sql)).scalar()


def test_what_is_loaded_and_what_is_dropped(env, tmp_path):
    load(env, write(tmp_path))
    with env.connect() as c:
        tags = dict(c.execute(text("SELECT tag, count(*) FROM terminology.concept GROUP BY 1")).all())
        kinds = dict(c.execute(text("SELECT kind, count(*) FROM terminology.term GROUP BY 1")).all())
        rels = {(r.source_code, r.rel, r.target_code) for r in c.execute(text(
            "SELECT source_code, rel, target_code FROM terminology.relation"))}
    assert tags == {"IN": 3, "SCDC": 2, "SCD": 2, "SBD": 1, "BN": 1, "SBDC": 1, "MIN": 1, "PIN": 1}
    assert kinds == {"IN": 3, "SCD": 2, "SBD": 1, "BN": 1, "MIN": 1, "PIN": 1, "SY": 1}   # SCDC/SBDC are walk-only: no search terms
    assert ("901", "consists_of", "900") in rels and ("900", "has_ingredient", "723") in rels   # subject -> object
    assert ("723", "ingredient_of", "900") not in rels and not any("MTHSPL" in str(r) for r in rels)
    assert len(rels) == 12


def test_ingredients_from_every_kind_of_concept(env, tmp_path):
    load(env, write(tmp_path))
    db = sessionmaker(bind=env)()
    names = lambda code: sorted(n for _, n in t.ingredients_of(db, code))        # noqa: E731
    assert names("901") == ["amoxicillin"]                                       # SCD -> SCDC -> IN
    assert names("902") == ["amoxicillin"]                                       # SBD -> SCD -> SCDC -> IN
    assert names("903") == ["amoxicillin"]                                       # BN -> IN
    assert names("900") == ["amoxicillin"]                                       # a component
    assert names("905") == ["amoxicillin", "clavulanate"]                        # MIN -> IN, IN
    assert names("907") == ["amoxicillin", "clavulanate"]                        # combination SCD
    assert names("908") == ["amoxicillin"]                                       # PIN -> IN
    assert names("723") == ["amoxicillin"]                                       # an IN is itself
    assert names("0") == []
    db.close()


def test_an_ingredient_never_expands_to_the_products_that_contain_it(env, tmp_path):
    load(env, write(tmp_path))
    db = sessionmaker(bind=env)()
    assert [n for _, n in t.ingredients_of(db, "48203")] == ["clavulanate"]      # not "amoxicillin" via the combination
    db.close()


def test_reload_replaces_rxnorm_and_leaves_other_systems_alone(env, tmp_path):
    with env.begin() as c:
        c.execute(text("INSERT INTO terminology.concept VALUES ('ICD10', 'R07.4', 'Chest pain', 'leaf')"))
    folder = write(tmp_path)
    load(env, folder)
    load(env, folder)                                                            # twice: no duplicates
    assert scalar(env, "SELECT count(*) FROM terminology.concept WHERE system='RXNORM'") == 12
    assert scalar(env, "SELECT count(*) FROM terminology.concept WHERE system='ICD10'") == 1


def test_a_wrong_file_changes_nothing(env, tmp_path):
    folder = write(tmp_path)
    load(env, folder)
    empty = write(tmp_path, "other", conso_lines=[conso("1", "IN", "x", sab="MTHSPL")], rel_lines=[""])
    with pytest.raises(RuntimeError, match="Nothing was changed"):
        load_rxnorm.main([str(empty)])
    assert scalar(env, "SELECT count(*) FROM terminology.concept WHERE system='RXNORM'") == 12   # old data intact


def test_folder_detection(tmp_path):
    write(tmp_path, "rrf")
    assert load_rxnorm.find_folder(str(tmp_path)) == tmp_path / "rrf"            # the release root -> the FULL set
    assert load_rxnorm.find_folder(str(tmp_path / "rrf")) == tmp_path / "rrf"
    with pytest.raises(SystemExit):
        load_rxnorm.find_folder(str(tmp_path / "nothing"))


def test_picker_lists_ingredients_before_dosage_forms(env, tmp_path):
    load(env, write(tmp_path))
    db = sessionmaker(bind=env)()
    hits = t.search_drugs(db, "amox")
    assert [h["tag"] for h in hits][0] in ("IN", "MIN")
    assert {"SCDC", "SBDC"}.isdisjoint({h["tag"] for h in hits})
    db.close()
