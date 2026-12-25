"""Moteur RAG hybride TenderScope (Séance 3).

Pipeline complet, instrumenté étape par étape :

    question ─┬─► 1. encodage E5 (bi-encoder) ─► 2. recherche dense Qdrant (HNSW, Top-20) ─┐
              └─► 3. recherche lexicale BM25 (Top-20) ─────────────────────────────────────┤
                                                       4. fusion RRF (k = 60)
                                                       5. reranking Cross-Encoder (10 → Top-5)
                                                       6. génération LLM Gemini (streaming, TTFT)

Pourquoi hybride ?
- le dense trouve par le SENS (« ménage » ≈ « nettoyage ») mais rate les entités rares
  (références comme « 27SRP03 », noms propres, codes) ;
- BM25 trouve les MOTS exacts mais rate les synonymes ;
- RRF fusionne les RANGS (pas les scores, qui ne sont pas sur la même échelle) :
      score_rrf(d) = Σ_listes 1 / (k + rang(d)),  k = 60
- le Cross-Encoder lit la question ET le passage ensemble (attention croisée) : plus précis
  qu'un bi-encoder, mais plus lent, d'où son usage sur 20 candidats seulement.

Usage minimal :
    from app.services.rag_engine import HybridRAGEngine
    engine = HybridRAGEngine()
    result = engine.answer("Qui achète des lanternes pour l'éclairage public ?")
    print(result.answer, result.timings)
"""

from __future__ import annotations

import json
import logging
import os
import pickle
import re
import time
import unicodedata
from collections.abc import AsyncIterator, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from app.ingestion.config import Settings, get_settings
from app.ingestion.embeddings import load_embedder
from app.services.reranker import load_reranker as build_reranker

logger = logging.getLogger("tenderscope.rag")

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / ".cache" / "bm25"

RRF_K = 60
CANDIDATES = int(os.getenv("RETRIEVAL_CANDIDATES", "20"))  # Top-20 par voie (dense, BM25)
# Choix mesuré (docs/S3/choix_reranker.md) : reclasser les 10 meilleurs candidats RRF, textes
# tronqués à 128 tokens → 4 fois plus rapide sur CPU, même Recall@5 et même Hit@1 que 20 × 256.
RERANK_CANDIDATES = int(os.getenv("RERANK_CANDIDATES", "10"))
TOP_K = 5
RERANK_MAX_LENGTH = int(os.getenv("RERANK_MAX_LENGTH", "128"))
# Fournisseurs LLM, via l'API compatible OpenAI : gemini (gratuit, sans carte bancaire, par défaut)
# ou ollama (local, optionnel). Choix par LLM_PROVIDER dans .env.
LLM_PROVIDERS: dict[str, dict[str, str | None]] = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-3.5-flash-lite",
        "key_env": "GEMINI_API_KEY",
    },
    "ollama": {"base_url": "http://127.0.0.1:11434/v1", "model": "qwen2.5:3b", "key_env": None},
}


def llm_config(provider: str | None = None) -> dict[str, str]:
    """Fournisseur, URL, modèle et clé du LLM, lus dans .env (LLM_PROVIDER, LLM_MODEL_NAME)."""
    name = (provider or os.getenv("LLM_PROVIDER") or "gemini").strip().lower()
    if name not in LLM_PROVIDERS:
        name = "gemini"
    cfg = LLM_PROVIDERS[name]
    key_env = cfg["key_env"]
    key = os.getenv(key_env, "").strip() if key_env else "ollama"
    base = str(cfg["base_url"])
    return {
        "provider": name,
        "base_url": os.getenv("OLLAMA_BASE_URL", base) if name == "ollama" else base,
        "model": os.getenv("LLM_MODEL_NAME") or str(cfg["model"]),
        "api_key": key,
    }


# Seuils de la fiche d'évaluation S3 (ms)
SLA_MS = {"encode": 30, "dense": 40, "sparse": 15, "rrf": 5, "rerank": 150, "ttft": 600, "total": 1000}

REFUSAL = "Je ne trouve pas cette information dans les avis fournis."
SYSTEM_PROMPT = (
    "Tu es TenderScope, assistant de veille des marchés publics pour les PME françaises.\n"
    "Règles strictes :\n"
    "1. Réponds UNIQUEMENT à partir des extraits d'avis BOAMP fournis dans le contexte.\n"
    "2. Des extraits hors sujet peuvent être présents : ignore-les. Dès qu'un extrait concerne la "
    "question, réponds avec ce qu'il contient.\n"
    "3. Chaque fait (acheteur, objet, date limite, montant, lot) doit être suivi de sa source "
    "entre crochets, par exemple [Avis 26-116360].\n"
    f"4. Si aucun extrait ne concerne la question, réponds exactement : « {REFUSAL} » N'invente jamais.\n"
    "5. Réponds en français, en 3 à 6 phrases, sans préambule."
)
# Le LLM refuse parfois à tort (1 fois sur 8 mesurée avec l'ancienne consigne). Au-dessus de ce score
# Cross-Encoder, un passage pertinent existe : un refus est alors redemandé une fois, une seule.
REFUSAL_RETRY_MIN_SCORE = 0.01

# --- Tokenisation lexicale (BM25) -------------------------------------------------------------
_STOPWORDS = set(
    """a au aux avec ce ces cet cette d dans de des du elle en et est il ils je l la le les leur
    leurs lui ma mais me meme mes moi mon ne nos notre nous on ou par pas pour qu que qui sa se ses
    son sur ta te tes toi ton tu un une vos votre vous y ete etre avoir ont sont fait faire plus
    tout tous toute toutes quel quelle quels quelles est-ce comment combien quand dont cela ca""".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Minuscules, accents retirés, mots vides retirés, pluriel simple ramené au singulier."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    tokens = []
    for tok in _TOKEN_RE.findall(text):
        if tok in _STOPWORDS or len(tok) < 2:
            continue
        if len(tok) > 4 and tok.endswith(("s", "x")) and not tok.isdigit():
            tok = tok[:-1]
        tokens.append(tok)
    return tokens


class BM25Index:
    """BM25 Okapi (k1 = 1.5, b = 0.75 ; idf de Lucene, toujours positif), vectorisé :
    la matrice creuse documents × termes est pré-calculée par colonnes (une « posting list » par terme),
    une requête = somme de quelques colonnes. NumPy suffit : pas de SciPy (100 Mo) dans l'image Docker."""

    def __init__(self, corpus: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.vocab: dict[str, int] = {}
        rows: list[int] = []
        cols: list[int] = []
        tfs: list[int] = []
        lengths = np.zeros(len(corpus), dtype=np.float32)
        df: dict[int, int] = {}
        for i, doc in enumerate(corpus):
            lengths[i] = len(doc)
            counts: dict[int, int] = {}
            for tok in doc:
                j = self.vocab.setdefault(tok, len(self.vocab))
                counts[j] = counts.get(j, 0) + 1
            for j, c in counts.items():
                rows.append(i)
                cols.append(j)
                tfs.append(c)
                df[j] = df.get(j, 0) + 1
        n_docs = len(corpus)
        avgdl = float(lengths.mean()) if n_docs else 0.0
        idf = np.zeros(len(self.vocab), dtype=np.float32)
        for j, d in df.items():
            idf[j] = np.log((n_docs - d + 0.5) / (d + 0.5) + 1.0)
        rows_a, cols_a = np.array(rows, dtype=np.int32), np.array(cols, dtype=np.int32)
        tf = np.array(tfs, dtype=np.float32)
        norm = k1 * (1 - b + b * lengths[rows_a] / max(avgdl, 1e-9))
        weights = idf[cols_a] * tf * (k1 + 1) / (tf + norm)
        order = np.argsort(cols_a, kind="stable")  # regroupe les entrées par terme
        self.doc_ids = rows_a[order]
        self.weights = weights[order].astype(np.float32)
        counts_per_term = np.bincount(cols_a, minlength=len(self.vocab))
        self.offsets = np.concatenate(([0], np.cumsum(counts_per_term)))
        self.n_docs = n_docs

    def scores(self, query_tokens: list[str]) -> np.ndarray:
        scores = np.zeros(self.n_docs, dtype=np.float32)
        for tok in query_tokens:
            j = self.vocab.get(tok)
            if j is not None:
                span = slice(self.offsets[j], self.offsets[j + 1])
                scores[self.doc_ids[span]] += self.weights[span]  # un document au plus une fois par terme
        return scores


# --- Structures de résultat -------------------------------------------------------------------
@dataclass
class Hit:
    chunk_id: str
    doc_id: str
    text: str
    payload: dict[str, Any]
    score_dense: float | None = None
    rank_dense: int | None = None
    score_bm25: float | None = None
    rank_bm25: int | None = None
    score_rrf: float | None = None
    score_rerank: float | None = None

    def short(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if k not in ("text", "payload")} | {
            "objet": self.payload.get("objet", "")[:120],
            "acheteur": self.payload.get("acheteur", ""),
            "url": self.payload.get("source_url", ""),
        }


@dataclass
class RAGResult:
    question: str
    hits: list[Hit]
    timings: dict[str, float] = field(default_factory=dict)
    answer: str | None = None
    usage: dict[str, int] = field(default_factory=dict)
    mode: str = "hybrid_rerank"
    degraded: bool = False  # Qdrant indisponible : réponse construite avec BM25 seul

    @property
    def contexts(self) -> list[str]:
        return [h.text for h in self.hits]

    def sla(self) -> dict[str, bool]:
        return {k: self.timings[k] < v for k, v in SLA_MS.items() if k in self.timings}


def _header(p: dict[str, Any]) -> str:
    dep = ", ".join(p.get("departement") or []) or "?"
    return (
        f"[Avis BOAMP {p.get('doc_id')} | {str(p.get('objet', ''))[:160]} | "
        f"{str(p.get('acheteur', ''))[:80]} | dép. {dep} | {p.get('section', '')}]"
    )


def _payload_matches(p: dict[str, Any], flt: dict[str, Any] | None) -> bool:
    if not flt:
        return True
    if flt.get("departement") and flt["departement"] not in (p.get("departement") or []):
        return False
    if flt.get("category") and p.get("category") != str(flt["category"]).upper():
        return False
    if flt.get("deadline_after_ts") is not None:
        ts = p.get("date_limite_ts")
        if ts is None or ts < flt["deadline_after_ts"]:
            return False
    return True


# --- Moteur -----------------------------------------------------------------------------------
class HybridRAGEngine:
    """Retrieval hybride dense + BM25, fusion RRF, reranking Cross-Encoder, génération LLM."""

    def __init__(
        self,
        settings: Settings | None = None,
        collection: str | None = None,
        reranker_model: str | None = None,
        llm_model: str | None = None,
        load_reranker: bool = True,
    ) -> None:
        from qdrant_client import QdrantClient

        self.settings = settings or get_settings()
        self.collection = collection or self.settings.collection
        self.client = QdrantClient(host=self.settings.qdrant_host, port=self.settings.qdrant_port, timeout=30)
        self.embedder = load_embedder(self.settings)
        self.reranker_name: str = (
            reranker_model or os.getenv("RERANKER_MODEL_NAME") or "BAAI/bge-reranker-base"
        )
        self.reranker: Any = None
        if load_reranker:
            self.reranker = build_reranker(self.settings, self.reranker_name, RERANK_MAX_LENGTH)
        self.llm = llm_config()
        self.llm_model = llm_model or self.llm["model"]
        self._docs: list[dict[str, Any]] = []
        self._bm25: BM25Index | None = None
        self._pool = ThreadPoolExecutor(max_workers=2)
        self._load_bm25()
        self._warmup()

    # ----- index lexical ----------------------------------------------------------------------
    def _load_bm25(self) -> None:
        """Construit (ou recharge depuis le cache) l'index BM25 à partir des chunks de Qdrant :
        la même source que la recherche dense, donc les mêmes chunk_id des deux côtés."""
        count = self.client.count(self.collection, exact=True).count
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache = CACHE_DIR / f"v2_{self.collection}_{count}.pkl"
        if cache.exists():
            with cache.open("rb") as f:
                self._docs, self._bm25 = pickle.load(f)
            logger.info("Index BM25 rechargé du cache (%d chunks).", len(self._docs))
            return
        t0 = time.perf_counter()
        docs: list[dict[str, Any]] = []
        offset: Any = None
        while True:
            points, offset = self.client.scroll(
                self.collection, limit=1000, offset=offset, with_payload=True, with_vectors=False
            )
            for pt in points:
                p = dict(pt.payload or {})
                docs.append(
                    {
                        "chunk_id": str(p.get("chunk_id")),
                        "doc_id": str(p.get("doc_id")),
                        "text": f"{_header(p)}\n{p.get('content', '')}",
                        "payload": p,
                    }
                )
            if offset is None:
                break
        self._docs = docs
        self._bm25 = BM25Index([tokenize(d["text"]) for d in docs])
        with cache.open("wb") as f:
            pickle.dump((self._docs, self._bm25), f)
        logger.info(
            "Index BM25 construit : %d chunks, %d termes en %.1f s.",
            len(docs),
            len(self._bm25.vocab),
            time.perf_counter() - t0,
        )

    def _synthesis_chunk(self, doc_id: str) -> Hit | None:
        """Chunk « Fiche synthèse » (n° 000) d'un avis : objet, acheteur, département, date limite."""
        if not hasattr(self, "_by_chunk"):
            self._by_chunk = {d["chunk_id"]: d for d in self._docs}
        d = self._by_chunk.get(f"{doc_id}_c000")
        return Hit(d["chunk_id"], d["doc_id"], d["text"], d["payload"]) if d else None

    def _warmup(self) -> None:
        self.embedder.encode_query("échauffement")
        if self.reranker is not None:
            self.reranker.predict([("échauffement", "texte")], show_progress_bar=False)

    # ----- étapes du pipeline -----------------------------------------------------------------
    def dense_search(
        self,
        query: str,
        limit: int = CANDIDATES,
        filters: dict[str, Any] | None = None,
        vector: list[float] | None = None,
    ) -> tuple[list[Hit], dict[str, float]]:
        t0 = time.perf_counter()
        if vector is None:
            vector = self.embedder.encode_query(query)
        t1 = time.perf_counter()
        hits = self._qdrant_search(vector, limit, filters)
        t2 = time.perf_counter()
        return hits, {"encode": (t1 - t0) * 1000, "dense": (t2 - t1) * 1000}

    def _qdrant_search(self, vector: list[float], limit: int, filters: dict[str, Any] | None) -> list[Hit]:
        """Appel réseau à Qdrant (HNSW) : seule partie lancée dans un thread secondaire."""
        from qdrant_client.http import models as qm

        from app.ingestion.qdrant_store import build_filter

        flt = filters or {}
        res = self.client.search(
            collection_name=self.collection,
            query_vector=vector,
            limit=limit,
            with_payload=True,
            query_filter=build_filter(
                flt.get("departement"), flt.get("category"), None, flt.get("deadline_after_ts")
            ),
            search_params=qm.SearchParams(hnsw_ef=128),
        )
        hits = []
        for rank, r in enumerate(res, 1):
            p = dict(r.payload or {})
            hits.append(
                Hit(
                    str(p.get("chunk_id")),
                    str(p.get("doc_id")),
                    f"{_header(p)}\n{p.get('content', '')}",
                    p,
                    score_dense=float(r.score),
                    rank_dense=rank,
                )
            )
        return hits

    def sparse_search(
        self, query: str, limit: int = CANDIDATES, filters: dict[str, Any] | None = None
    ) -> tuple[list[Hit], dict[str, float]]:
        t0 = time.perf_counter()
        if self._bm25 is None:
            return [], {"sparse": 0.0}
        scores = self._bm25.scores(tokenize(query))
        order = np.argsort(-scores)
        hits: list[Hit] = []
        for idx in order:
            if scores[idx] <= 0 or len(hits) >= limit:
                break
            d = self._docs[idx]
            if not _payload_matches(d["payload"], filters):
                continue
            hits.append(
                Hit(
                    d["chunk_id"],
                    d["doc_id"],
                    d["text"],
                    d["payload"],
                    score_bm25=float(scores[idx]),
                    rank_bm25=len(hits) + 1,
                )
            )
        return hits, {"sparse": (time.perf_counter() - t0) * 1000}

    @staticmethod
    def reciprocal_rank_fusion(
        dense: list[Hit], sparse: list[Hit], k: int = RRF_K, top_n: int = CANDIDATES
    ) -> tuple[list[Hit], dict[str, float]]:
        """RRF : score(d) = Σ 1 / (k + rang). Fusionne des RANGS, donc insensible aux échelles
        (cosinus ∈ [-1, 1] contre BM25 non borné)."""
        t0 = time.perf_counter()
        merged: dict[str, Hit] = {}
        for lst in (dense, sparse):
            for rank, h in enumerate(lst, 1):
                cur = merged.get(h.chunk_id)
                if cur is None:
                    cur = merged[h.chunk_id] = Hit(h.chunk_id, h.doc_id, h.text, h.payload, score_rrf=0.0)
                cur.score_rrf = (cur.score_rrf or 0.0) + 1.0 / (k + rank)
                if h.score_dense is not None:
                    cur.score_dense, cur.rank_dense = h.score_dense, h.rank_dense
                if h.score_bm25 is not None:
                    cur.score_bm25, cur.rank_bm25 = h.score_bm25, h.rank_bm25
        fused = sorted(merged.values(), key=lambda h: h.score_rrf or 0.0, reverse=True)[:top_n]
        return fused, {"rrf": (time.perf_counter() - t0) * 1000}

    def rerank(self, query: str, hits: list[Hit], top_k: int = TOP_K) -> tuple[list[Hit], dict[str, float]]:
        t0 = time.perf_counter()
        if self.reranker is None or not hits:
            return hits[:top_k], {"rerank": 0.0}
        scores = self.reranker.predict(
            [(query, h.text) for h in hits], show_progress_bar=False, batch_size=len(hits)
        )
        for h, s in zip(hits, scores, strict=True):
            h.score_rerank = float(s)
        ranked = sorted(hits, key=lambda h: h.score_rerank or 0.0, reverse=True)[:top_k]
        return ranked, {"rerank": (time.perf_counter() - t0) * 1000}

    # ----- orchestration ----------------------------------------------------------------------
    def retrieve(
        self,
        query: str,
        top_k: int = TOP_K,
        filters: dict[str, Any] | None = None,
        mode: str = "hybrid_rerank",
    ) -> RAGResult:
        """mode : 'dense' (S2), 'hybrid' (dense + BM25 + RRF) ou 'hybrid_rerank' (S3, défaut)."""
        t0 = time.perf_counter()
        if mode == "dense":
            hits, tm = self.dense_search(query, top_k, filters)
            tm["retrieval_total"] = (time.perf_counter() - t0) * 1000
            return RAGResult(query, hits, tm, mode=mode)
        # L'encodage (PyTorch) reste dans le thread principal : lancer PyTorch dans deux threads crée deux
        # pools de calcul concurrents et ralentit ensuite le Cross-Encoder (mesuré : ×2). Seul l'appel
        # réseau à Qdrant part en parallèle du calcul BM25.
        t_enc = time.perf_counter()
        vector = self.embedder.encode_query(query)
        t_d = time.perf_counter()
        f_dense = self._pool.submit(self._qdrant_search, vector, CANDIDATES, filters)
        sparse, tm_s = self.sparse_search(query, CANDIDATES, filters)
        degraded = False
        try:
            dense = f_dense.result()
        except Exception as exc:  # noqa: BLE001  (BM25 est en mémoire : on répond quand même)
            logger.warning("Qdrant indisponible, repli sur BM25 seul : %s", exc)
            dense, degraded = [], True
        tm_d = {"encode": (t_d - t_enc) * 1000, "dense": (time.perf_counter() - t_d) * 1000}
        fused, tm_f = self.reciprocal_rank_fusion(dense, sparse)
        timings = tm_d | tm_s | tm_f
        if mode == "hybrid":
            hits = fused[:top_k]
        else:
            pool = fused[:RERANK_CANDIDATES]
            hits, tm_r = self.rerank(query, pool, top_k)
            # Si on demande plus de résultats que de candidats reclassés, on complète par l'ordre RRF.
            hits += [h for h in fused[RERANK_CANDIDATES:] if h not in hits][: max(0, top_k - len(hits))]
            timings |= tm_r
            # Décision MLOps (évaluation Ragas, cas G01) : les 5 meilleurs chunks peuvent tous venir des
            # « Détails » d'un avis, sans sa Fiche synthèse (acheteur, date limite) ; le LLM refusait alors
            # de répondre. On ajoute toujours la Fiche synthèse de l'avis classé n° 1 (≈ 150 tokens).
            if hits:
                synth = self._synthesis_chunk(hits[0].doc_id)
                if synth and all(h.chunk_id != synth.chunk_id for h in hits):
                    hits.append(synth)
        if not degraded:
            self._fill_cosine(vector, hits)
        timings["retrieval_total"] = (time.perf_counter() - t0) * 1000
        return RAGResult(query, hits, timings, mode=mode, degraded=degraded)

    def _fill_cosine(self, vector: list[float], hits: list[Hit]) -> None:
        """Similarité cosinus des passages trouvés par BM25 seul (score_dense absent), pour que la jauge
        de l'interface (S5) porte sur TOUTES les sources. rank_dense reste vide : le classement
        n'est pas modifié. Une erreur ici ne doit jamais bloquer la réponse."""
        from qdrant_client.http import models as qm

        missing = {h.chunk_id: h for h in hits if h.score_dense is None}
        if not missing:
            return
        try:
            res = self.client.search(
                collection_name=self.collection,
                query_vector=vector,
                limit=len(missing),
                with_payload=["chunk_id"],
                query_filter=qm.Filter(
                    must=[qm.FieldCondition(key="chunk_id", match=qm.MatchAny(any=list(missing)))]
                ),
                search_params=qm.SearchParams(exact=True),
            )
            for r in res:
                hit = missing.get(str((r.payload or {}).get("chunk_id")))
                if hit is not None:
                    hit.score_dense = float(r.score)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Similarité cosinus indisponible : %s", exc)

    def build_messages(self, question: str, hits: list[Hit]) -> list[dict[str, str]]:
        context = "\n\n".join(f"--- Extrait {i} ---\n{h.text}" for i, h in enumerate(hits, 1))
        user = f"Contexte (extraits d'avis BOAMP) :\n{context}\n\nQuestion : {question}"
        return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]

    def stream_generate(
        self,
        question: str,
        hits: list[Hit],
        timings: dict[str, float] | None = None,
        usage: dict[str, int] | None = None,
    ) -> Iterator[str]:
        """Génère la réponse en streaming (SSE) ; mesure le Time-To-First-Token."""
        import requests

        key = self.llm["api_key"]
        if not key or key.startswith("your_"):
            raise RuntimeError(f"Clé API absente pour {self.llm['provider']} : complétez le fichier .env.")
        body: dict[str, Any] = {
            "model": self.llm_model,
            "messages": self.build_messages(question, hits),
            "temperature": 0.1,
            "max_tokens": 1024,
            "stream": True,
        }  # inclut les tokens de réflexion de Gemini
        if self.llm["provider"] in ("ollama", "gemini"):
            body["stream_options"] = {"include_usage": True}
        effort = os.getenv("LLM_REASONING_EFFORT", "minimal" if self.llm["provider"] == "gemini" else "")
        if effort:
            body["reasoning_effort"] = effort  # réflexion minimale : premier token plus rapide
        t0 = time.perf_counter()
        for attempt in range(6):
            try:
                resp = requests.post(
                    f"{self.llm['base_url']}/chat/completions",
                    json=body,
                    stream=True,
                    timeout=300,
                    headers={"Authorization": f"Bearer {key}"},
                )
            except requests.exceptions.ConnectionError:
                if attempt == 5:
                    raise
                time.sleep(3 * (attempt + 1))  # réseau instable : on réessaie
                continue
            if resp.status_code == 400 and "reasoning_effort" in body:
                body.pop("reasoning_effort")  # modèle sans réglage de réflexion : on réessaie sans
                continue
            if resp.status_code not in (429, 503):
                break
            time.sleep(2**attempt)  # quota dépassé ou service saturé : on réessaie en espaçant
        resp.raise_for_status()
        first = True
        for raw in resp.iter_lines():
            line = raw.decode("utf-8")
            if not line or not line.startswith("data: "):
                continue
            data = line[6:]
            if data.strip() == "[DONE]":
                break
            chunk = json.loads(data)
            if chunk.get("usage") and usage is not None:
                usage.update({k: int(v) for k, v in chunk["usage"].items() if isinstance(v, int)})
            delta = (chunk.get("choices") or [{}])[0].get("delta", {}).get("content")
            if delta:
                if first and timings is not None:
                    timings["ttft"] = (time.perf_counter() - t0) * 1000
                    first = False
                yield delta
        if timings is not None:
            timings["generation"] = (time.perf_counter() - t0) * 1000

    async def astream_generate(
        self,
        question: str,
        hits: list[Hit],
        timings: dict[str, float] | None = None,
        usage: dict[str, int] | None = None,
    ) -> AsyncIterator[str]:
        """Version asynchrone (httpx.AsyncClient) utilisée par l'API FastAPI : aucun appel bloquant.

        Le début du texte est retenu tant qu'il peut encore être la phrase de refus (quelques lettres),
        pour pouvoir redemander une fois sans que l'utilisateur voie un refus injustifié."""
        from app.services import llm_client

        messages = self.build_messages(question, hits)
        relevant = any((h.score_rerank or 0.0) >= REFUSAL_RETRY_MIN_SCORE for h in hits)
        held, released = "", not relevant
        async for token in llm_client.astream_chat(self.llm, self.llm_model, messages, timings, usage):
            if released:
                yield token
                continue
            held += token
            if (
                not (text := held.lstrip(" \n«\u00a0"))
                or REFUSAL.startswith(text)
                or text.startswith(REFUSAL)
            ):
                continue
            released = True
            yield held
        if released:
            return
        logger.warning("Refus du LLM malgré un passage pertinent : nouvelle tentative")
        extra: dict[str, int] = {}
        answered = False
        try:
            async for token in llm_client.astream_chat(self.llm, self.llm_model, messages, timings, extra):
                answered = True
                yield token
        except llm_client.LLMError:
            if answered:
                raise
        if not answered:
            yield held
        if usage is not None:  # les deux appels sont comptés
            for key, value in extra.items():
                usage[key] = usage.get(key, 0) + value

    def answer(
        self,
        question: str,
        top_k: int = TOP_K,
        filters: dict[str, Any] | None = None,
        mode: str = "hybrid_rerank",
    ) -> RAGResult:
        result = self.retrieve(question, top_k, filters, mode)
        usage: dict[str, int] = {}
        result.answer = "".join(self.stream_generate(question, result.hits, result.timings, usage)).strip()
        result.usage = usage
        # « Latence avant affichage » = retrieval + premier token (ce que voit l'utilisateur).
        result.timings["total"] = result.timings["retrieval_total"] + result.timings.get("ttft", 0.0)
        return result
