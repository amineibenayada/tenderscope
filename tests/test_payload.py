import json
import uuid
from pathlib import Path

from app.ingestion.boamp import parse_record
from app.ingestion.payload import build_chunks

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "boamp_record_synthetique.json").read_text("utf-8")
)
REQUIRED = {
    "doc_id",
    "chunk_id",
    "source",
    "page",
    "page_number",
    "category",
    "content",
    "departement",
    "date_limite_ts",
    "section",
    "embedding_model",
    "chunk_strategy",
}


def test_payload_contains_required_metadata():
    chunks = build_chunks(parse_record(FIXTURE), 128, 16, embedding_model="test-model")
    assert chunks
    for c in chunks:
        assert REQUIRED <= set(c.payload)
        uuid.UUID(c.point_id)  # identifiant UUID valide
        assert c.text_to_embed.startswith("[Avis BOAMP 26-999001")
        assert c.payload["content"] in c.text_to_embed


def test_point_ids_deterministic_and_unique():
    notice = parse_record(FIXTURE)
    a = [c.point_id for c in build_chunks(notice, 128, 16)]
    b = [c.point_id for c in build_chunks(notice, 128, 16)]
    assert a == b and len(set(a)) == len(a)


def test_chunk_ids_sequential():
    chunks = build_chunks(parse_record(FIXTURE), 128, 16)
    assert [c.payload["chunk_id"] for c in chunks] == [f"26-999001_c{i:03d}" for i in range(len(chunks))]
