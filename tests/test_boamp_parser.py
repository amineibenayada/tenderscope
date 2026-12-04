import json
from pathlib import Path

from app.ingestion.boamp import extract_cpv, iter_raw_records, parse_record

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "boamp_record_synthetique.json").read_text("utf-8")
)


def test_parse_record_structured_fields():
    n = parse_record(FIXTURE)
    assert n is not None
    assert n.doc_id == "26-999001"
    assert n.departements == ["07"]
    assert n.category == "SERVICES"
    assert n.cpv == ["72253000"]
    assert "Prix" in n.criteres and "60" in n.criteres
    assert n.date_limite_ts is not None
    assert "&" not in n.objet


def test_parse_record_sections_and_no_pii():
    n = parse_record(FIXTURE)
    titles = [title for title, _ in n.sections]
    assert titles == ["Fiche synthèse", "Détails de l'avis"]
    full_text = "\n".join(text for _, text in n.sections)
    assert "Jean Dupont" not in full_text
    assert "jean.dupont@testville.fr" not in full_text
    assert "support@testville.fr" not in full_text and "06 11 22 33 44" not in full_text
    assert "350 postes de travail" in full_text


def test_parse_record_rejects_incomplete():
    assert parse_record({"idweb": "1"}) is None
    assert parse_record({"objet": "sans id"}) is None


def test_parse_record_uppercase_keys_and_string_lists():
    rec = {"IDWEB": "26-1", "OBJET": "Travaux de voirie", "CODE_DEPARTEMENT": "13",
           "TYPE_MARCHE": "travaux", "DONNEES": "pas du json"}
    n = parse_record(rec)
    assert n.departements == ["13"] and n.type_marche == ["TRAVAUX"]
    assert len(n.sections) == 1


def test_extract_cpv_checks_path():
    donnees = {"montant": "12345678", "CPV": {"principal": "45233140-2"},
               "eforms": {"ItemClassificationCode": "90910000"}}
    assert extract_cpv(donnees) == ["45233140", "90910000"]


def test_iter_raw_records_skips_corrupted_lines():
    lines = ['{"idweb": "1"}', "{corrompu", "", "[1, 2]"]
    assert list(iter_raw_records(lines)) == [{"idweb": "1"}, None, None]
    # ligne vide ignorée, JSON non-objet -> None
