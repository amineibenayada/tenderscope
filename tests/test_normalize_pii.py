from app.ingestion.normalize import as_list, normalize_departement, normalize_text
from app.ingestion.pii import scrub_record, scrub_text


def test_normalize_text_double_escape_nbsp_quotes():
    raw = "Maintenance&amp;nbsp;du parc l’informatique  <b>urgent</b>"
    assert normalize_text(raw) == "Maintenance du parc l'informatique urgent"


def test_normalize_text_preserves_table_lines():
    raw = "Titre\n| Lot | Montant |\n|---|---|\n| 1 | 10 000 |"
    assert normalize_text(raw).count("\n") == 3


def test_normalize_departement():
    assert normalize_departement("7") == "07"
    assert normalize_departement("20A") == "2A"
    assert normalize_departement("971") == "971"
    assert normalize_departement("") is None


def test_as_list():
    assert as_list(None) == []
    assert as_list("SERVICES") == ["SERVICES"]
    assert as_list(["a", "", None, "b"]) == ["a", "b"]


def test_scrub_text_masks_email_and_phone():
    text = "Ecrire a jean.dupont@ville.fr ou appeler le 01 23 45 67 89 / +33 6 11 22 33 44"
    out = scrub_text(text)
    assert "@" not in out and "67 89" not in out
    assert out.count("[TEL]") == 2


def test_scrub_record_removes_contact_keys():
    rec = {"objet": "x", "communication": {"mel": "a@b.fr", "nomContact": "X", "adresse": "1 rue"}}
    out = scrub_record(rec)
    assert out["communication"] == {"adresse": "1 rue"}


def test_pii_key_matches_words_not_substrings():
    from app.ingestion.pii import is_pii_key

    # Bug réel évité : "datelimitereponse" contient "tel" mais n'est pas une PII.
    for key in ["datelimitereponse", "DATE_LIMITE_REPONSE", "hotel", "intitule", "telecom"]:
        assert not is_pii_key(key), key
    for key in [
        "mel",
        "tel",
        "cbc:Telephone",
        "cbc:ElectronicMail",
        "cac:Contact",
        "nomContact",
        "courriel",
        "cbc:Telefax",
    ]:
        assert is_pii_key(key), key


def test_scrub_record_keeps_deadline():
    rec = {"datelimitereponse": "2027-01-04T10:00:00+00:00", "tel": "0102030405"}
    assert scrub_record(rec) == {"datelimitereponse": "2027-01-04T10:00:00+00:00"}
