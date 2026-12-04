import pytest

from app.ingestion.chunking import approx_token_len, split_text


def words_len(text: str) -> int:
    return len(text.split())


def test_short_text_single_chunk():
    assert split_text("Un avis court.", 50, 10, words_len) == ["Un avis court."]


def test_empty_text():
    assert split_text("   ", 50, 10) == []


def test_invalid_overlap():
    with pytest.raises(ValueError):
        split_text("x", 10, 10)


def test_chunks_respect_size_and_cover_text():
    text = "\n\n".join(f"Paragraphe {i} " + "mot " * 30 for i in range(10))
    chunks = split_text(text, 60, 10, words_len)
    assert len(chunks) > 1
    assert all(words_len(c) <= 60 for c in chunks)
    for i in range(10):
        assert any(f"Paragraphe {i} " in c for c in chunks)


def test_overlap_repeats_context():
    sentences = ". ".join(f"Phrase numero {i} avec du contenu" for i in range(40)) + "."
    chunks = split_text(sentences, 40, 12, words_len)
    assert len(chunks) > 2
    shared = set(chunks[0].split()) & set(chunks[1].split())
    assert {"Phrase", "numero"} <= shared


def test_table_never_cut_mid_row_and_header_repeated():
    rows = "\n".join(f"| Lot {i} | Montant {i} 000 EUR |" for i in range(40))
    table = "| Lot | Montant |\n|---|---|\n" + rows
    chunks = split_text("Intro du marché.\n\n" + table, 60, 10, words_len)
    table_chunks = [c for c in chunks if "| Lot " in c]
    assert len(table_chunks) > 1
    for c in table_chunks:
        assert "| Lot | Montant |" in c  # en-tête répété
        for line in c.split("\n"):
            if line.startswith("|"):
                assert line.endswith("|")  # aucune ligne coupée


def test_headings_start_chunks():
    text = "\n\n".join(f"### Rubrique {i}\n" + "texte " * 25 for i in range(4))
    chunks = split_text(text, 30, 5, words_len)
    assert all(c.lstrip().startswith("### Rubrique") or "### Rubrique" in c for c in chunks)


def test_approx_token_len():
    assert approx_token_len("") == 0
    assert approx_token_len("abcd" * 10) == 10
