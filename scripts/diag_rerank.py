"""Diagnostic : quantization dynamique int8 du Cross-Encoder (CPU)."""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
from sentence_transformers import CrossEncoder

from app.services.rag_engine import HybridRAGEngine

golden = json.loads(Path("data/benchmark_golden.json").read_text(encoding="utf-8"))["triplets"]
eng = HybridRAGEngine(load_reranker=False)
pools = {}
for t in golden:
    d, _ = eng.dense_search(t["question"], 20)
    s, _ = eng.sparse_search(t["question"], 20)
    pools[t["id"]], _ = eng.reciprocal_rank_fusion(d, s)
for quant in (False, True):
    for threads in (14, 6):
        torch.set_num_threads(threads)
        m = CrossEncoder("BAAI/bge-reranker-base", max_length=128, device="cpu")
        if quant:
            m.model = torch.quantization.quantize_dynamic(m.model, {torch.nn.Linear}, dtype=torch.qint8)
        m.predict([("a", "b")])
        lat, hit1 = [], 0
        for t in golden:
            pool = pools[t["id"]][:10]
            t0 = time.perf_counter()
            sc = m.predict([(t["question"], h.text) for h in pool], batch_size=10)
            lat.append((time.perf_counter() - t0) * 1000)
            best = pool[int(sc.argmax())].doc_id
            hit1 += best in t["expected_doc_ids"]
        print(
            f"int8={quant} threads={threads}: moyenne {sum(lat) / len(lat):.0f} ms, Hit@1 {hit1}/{len(golden)}"
        )
