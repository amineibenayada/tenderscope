"""Évaluation MLOps S3 avec Ragas sur le Golden Dataset.

Pour chaque question : le moteur hybride récupère 5 chunks, le LLM générateur rédige la réponse, puis
Ragas note avec un LLM juge (fournisseur choisi par LLM_PROVIDER : gemini par défaut, ollama ou mistral) :
  - Faithfulness      : part des affirmations de la réponse justifiées par le contexte (anti-hallucination)
  - Answer Relevancy  : la réponse répond-elle bien à la question ? (questions régénérées + similarité)
  - Context Recall    : part de la réponse de référence retrouvée dans les chunks récupérés

    python scripts/evaluate_ragas.py              # les 15 questions
    python scripts/evaluate_ragas.py --limit 5    # les 5 premières

Prérequis : GEMINI_API_KEY (ou Ollama démarré, ou MISTRAL_API_KEY) dans .env. Sorties : reports/ragas_s3.json, docs/S3/resultats_ragas.md
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.rag_engine import SLA_MS, HybridRAGEngine  # noqa: E402

THRESHOLDS = {"faithfulness": 0.85, "answer_relevancy": 0.80, "context_recall": 0.80}


def e5_embeddings(embedder):
    """Adaptateur LangChain → notre modèle E5 (les deux côtés sont des questions : préfixe « query: »)."""
    from langchain_core.embeddings import Embeddings

    class E5Embeddings(Embeddings):
        def embed_query(self, text: str) -> list[float]:
            return embedder.encode_query(text)

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return [embedder.encode_query(t) for t in texts]

    return E5Embeddings()


def clean(v) -> float | None:
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    engine = HybridRAGEngine()
    llm = engine.llm
    rate_limited = llm["provider"] in ("gemini", "mistral")  # quotas gratuits : requêtes par minute

    golden = json.loads((ROOT / "data" / "benchmark_golden.json").read_text(encoding="utf-8"))
    triplets = golden["triplets"][: args.limit]

    # 1. Génération des réponses par le pipeline complet
    rows, runs = [], []
    for t in triplets:
        res = engine.answer(t["question"])
        rows.append({"user_input": t["question"], "response": res.answer,
                     "retrieved_contexts": res.contexts, "reference": t["reference"]})
        runs.append({"id": t["id"], "question": t["question"], "answer": res.answer,
                     "retrieved_doc_ids": [h.doc_id for h in res.hits],
                     "expected_doc_ids": t["expected_doc_ids"],
                     "timings_ms": {k: round(v, 1) for k, v in res.timings.items()}, "usage": res.usage})
        print(f"{t['id']} TTFT {res.timings.get('ttft', 0):.0f} ms | {res.answer[:90]}…")
        if rate_limited:
            time.sleep(6)  # quota gratuit (environ 10 requêtes / minute)

    # 2. Notation Ragas (LLM juge via API compatible OpenAI : Ollama ou Mistral)
    from langchain_openai import ChatOpenAI
    from ragas import EvaluationDataset, RunConfig, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextRecall, ResponseRelevancy

    default_judge = {"ollama": "qwen2.5:7b", "mistral": "mistral-large-latest"}.get(llm["provider"], llm["model"])
    judge_name = os.getenv("JUDGE_MODEL_NAME", default_judge)
    judge = LangchainLLMWrapper(ChatOpenAI(model=judge_name, base_url=llm["base_url"],
                                           api_key=llm["api_key"], temperature=0, max_retries=6,
                                           timeout=900))
    embeddings = LangchainEmbeddingsWrapper(e5_embeddings(engine.embedder))
    result = evaluate(
        EvaluationDataset.from_list(rows),
        # Ollama et Gemini ne renvoient qu'une réponse par appel (paramètre n) : 1 question régénérée.
        metrics=[Faithfulness(), ResponseRelevancy(strictness=3 if llm["provider"] == "mistral" else 1),
                 LLMContextRecall()],
        llm=judge, embeddings=embeddings,
        run_config=RunConfig(max_workers=1, timeout=900, max_retries=15, max_wait=90),
        raise_exceptions=False, show_progress=True,
    )
    df = result.to_pandas()
    for run, (_, r) in zip(runs, df.iterrows(), strict=True):
        run["scores"] = {m: clean(r.get(m)) for m in THRESHOLDS}

    means = {}
    for m in THRESHOLDS:
        vals = [r["scores"][m] for r in runs if r["scores"][m] is not None]
        means[m] = round(statistics.mean(vals), 3) if vals else None

    def mean_t(key: str) -> float | None:
        vals = [r["timings_ms"][key] for r in runs if key in r["timings_ms"]]
        return round(statistics.mean(vals), 1) if vals else None

    latency = {k: mean_t(k) for k in ("encode", "dense", "sparse", "rrf", "rerank", "ttft",
                                       "retrieval_total", "total", "generation")}
    tokens = {k: round(statistics.mean(r["usage"].get(k, 0) for r in runs), 1)
              for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
    out = {"date": date.today().isoformat(), "provider": llm["provider"], "generator": engine.llm_model,
           "judge": judge_name,
           "embedding_model": engine.settings.embedding_model, "reranker": engine.reranker_name,
           "thresholds": THRESHOLDS, "means": means, "latency_mean_ms": latency,
           "tokens_mean": tokens, "runs": runs}
    (ROOT / "reports" / "ragas_s3.json").write_text(json.dumps(out, indent=2, ensure_ascii=False),
                                                    encoding="utf-8")

    def fmt(v, m):
        return "—" if v is None else f"{v:.2f} {'✅' if v >= THRESHOLDS[m] else '⚠️'}"

    lines = ["# Résultats Ragas — Séance 3", "",
             f"- **Date :** {out['date']} | **Questions :** {len(runs)} (`data/benchmark_golden.json`)",
             f"- **Générateur :** `{engine.llm_model}` | **Juge :** `{judge_name}` | "
             f"**Reranker :** `{engine.reranker_name}`", "",
             "| ID | Question | Faithfulness ≥ 0,85 | Answer Relevance ≥ 0,80 | Context Recall ≥ 0,80 |",
             "|---|---|---|---|---|"]
    for r in runs:
        s = r["scores"]
        lines.append(f"| {r['id']} | {r['question']} | {fmt(s['faithfulness'], 'faithfulness')} | "
                     f"{fmt(s['answer_relevancy'], 'answer_relevancy')} | "
                     f"{fmt(s['context_recall'], 'context_recall')} |")
    lines.append(f"| **MOYENNE** | | **{fmt(means['faithfulness'], 'faithfulness')}** | "
                 f"**{fmt(means['answer_relevancy'], 'answer_relevancy')}** | "
                 f"**{fmt(means['context_recall'], 'context_recall')}** |")
    lines += ["", "## Latence moyenne et budget de tokens", "",
              "| Étape | Moyenne (ms) | Seuil (ms) |", "|---|---|---|"]
    for k in ("encode", "dense", "sparse", "rrf", "rerank", "ttft", "total"):
        if latency.get(k) is not None:
            lines.append(f"| {k} | {latency[k]} | < {SLA_MS[k]} |")
    lines += ["", f"Tokens par question (moyenne) : {tokens['prompt_tokens']} en entrée, "
              f"{tokens['completion_tokens']} en sortie.", "", "## Réponses générées", ""]
    for r in runs:
        lines += [f"**{r['id']} — {r['question']}**", "", f"> {r['answer']}", ""]
    (ROOT / "docs" / "S3").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs" / "S3" / "resultats_ragas.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n" + "=" * 70)
    for m, v in means.items():
        print(f" {m:18s} {v if v is not None else '—'}   (seuil {THRESHOLDS[m]})")
    print(f" TTFT moyen {latency['ttft']} ms | latence avant affichage {latency['total']} ms")
    print("=" * 70)
    print("Rapports : reports/ragas_s3.json, docs/S3/resultats_ragas.md")


if __name__ == "__main__":
    main()
