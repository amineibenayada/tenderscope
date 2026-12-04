"""Construction des chunks indexables (texte à vectoriser + payload Qdrant).

Innovation « Contextual Chunk Header » : chaque chunk est préfixé, pour la
vectorisation uniquement, d'un en-tête rappelant l'avis d'origine (n°, objet,
acheteur, département, section). Un chunk « Critères : prix 60 %, valeur
technique 40 % » isolé ne dit pas DE QUEL marché il parle ; avec l'en-tête,
son vecteur porte ce contexte et la recherche devient beaucoup plus précise.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.ingestion.boamp import Notice
from app.ingestion.chunking import LengthFn, approx_token_len, split_text

# Espace de noms fixe : un même (avis, chunk, stratégie) donne toujours le même UUID.
TENDERSCOPE_NS = uuid.UUID("6f1c2a7e-3b4d-5e6f-8a9b-0c1d2e3f4a5b")
_HEADING_RE = re.compile(r"^### (.+)$", re.MULTILINE)


@dataclass
class ChunkRecord:
    point_id: str
    text_to_embed: str
    payload: dict


def contextual_header(n: Notice, section: str) -> str:
    dep = ", ".join(n.departements) or "?"
    return f"[Avis BOAMP {n.doc_id} | {n.objet[:160]} | {n.acheteur[:80]} | dép. {dep} | {section}]"


def build_chunks(
    notice: Notice,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
    length_fn: LengthFn = approx_token_len,
    strategy: str = "recursive_512_64",
    embedding_model: str = "",
) -> list[ChunkRecord]:
    records: list[ChunkRecord] = []
    ingested_at = datetime.now(UTC).isoformat(timespec="seconds")
    content_hash = notice.content_hash()
    index = 0
    for section, text in notice.sections:
        header = contextual_header(notice, section)
        # Le budget inclut l'en-tête + ~8 tokens de marge (préfixe 'passage: ' et tokens
        # spéciaux [CLS]/[SEP]) : aucun chunk n'est tronqué par la fenêtre du modèle.
        budget = max(64, chunk_size - length_fn(header) - 8)
        overlap = min(chunk_overlap, budget // 2)
        for piece in split_text(text, budget, overlap, length_fn):
            chunk_id = f"{notice.doc_id}_c{index:03d}"
            point_id = str(uuid.uuid5(TENDERSCOPE_NS, f"{notice.doc_id}:{index}:{strategy}"))
            payload = {
                # --- Traçabilité (exigences US-01 / consigne S2) ---
                "doc_id": notice.doc_id,
                "chunk_id": chunk_id,
                "chunk_index": index,
                "source": "BOAMP",
                "source_url": notice.url,
                "page": 1,  # un avis BOAMP = une page web ; les PDF de DCE (S7+) auront page > 1
                "page_number": 1,
                "section": section,
                "rubriques": _HEADING_RE.findall(piece),
                "category": notice.category,
                "content": piece,
                # --- Métadonnées de filtrage à chaud (payload indexé) ---
                "departement": notice.departements,
                "type_marche": notice.type_marche,
                "descripteurs": notice.descripteurs,
                "cpv": notice.cpv,
                "acheteur": notice.acheteur,
                "objet": notice.objet,
                "nature": notice.nature,
                "procedure": notice.procedure,
                "famille": notice.famille,
                "date_parution": notice.date_parution,
                "date_limite": notice.date_limite,
                "date_limite_ts": notice.date_limite_ts,
                # --- MLOps / reproductibilité ---
                "char_count": len(piece),
                "token_count": length_fn(piece),
                "content_hash": content_hash,
                "chunk_hash": hashlib.sha256(piece.encode("utf-8")).hexdigest()[:16],
                "chunk_strategy": strategy,
                "embedding_model": embedding_model,
                "ingested_at": ingested_at,
            }
            records.append(ChunkRecord(point_id, f"{header}\n{piece}", payload))
            index += 1
    return records
