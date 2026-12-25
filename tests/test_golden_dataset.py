"""Intégrité du Golden Dataset : un benchmark n'a de valeur que si sa vérité terrain est saine."""

from __future__ import annotations

import json
from pathlib import Path

TRIPLETS = json.loads((Path(__file__).parents[1] / "data/benchmark_golden.json").read_text("utf-8"))[
    "triplets"
]


def test_at_least_15_unique_triplets():
    assert len(TRIPLETS) >= 15
    assert len({t["id"] for t in TRIPLETS}) == len({t["question"] for t in TRIPLETS}) == len(TRIPLETS)


def test_each_reference_names_its_expected_notice():
    for t in TRIPLETS:
        assert t["question"].strip() and t["expected_doc_ids"], t["id"]
        for doc_id in t["expected_doc_ids"]:
            assert doc_id in t["reference"] and doc_id in t["url"], t["id"]
