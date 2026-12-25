"""Prépare un BROUILLON de 10 questions de benchmark à partir des avis réellement indexés.

Le script tire 10 avis variés (catégories et départements différents) et pré-remplit
``data/benchmark/questions_s2.json`` avec l'avis attendu (vérité terrain = son idweb).

ÉTAPE HUMAINE OBLIGATOIRE (anti-vibe-check) : réécrire chaque champ "question" avec
VOS mots, comme le formulerait une PME, SANS recopier l'objet (sinon le benchmark ne
mesure que la correspondance lexicale). Le benchmark refuse les questions vides.

    python scripts/build_benchmark_draft.py --input data/raw/boamp
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ingest import load_notices  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/raw/boamp")
    parser.add_argument("--n", type=int, default=10)
    parser.add_argument("--out", default="data/benchmark/questions_s2.json")
    parser.add_argument("--force", action="store_true", help="Écrase un fichier existant")
    args = parser.parse_args()

    out = Path(args.out)
    if out.exists() and not args.force:
        sys.exit(f"{out} existe déjà (utilisez --force pour l'écraser).")

    notices, _ = load_notices(Path(args.input), None)
    rng = random.Random(7)
    rng.shuffle(notices)
    picked, seen = [], set()
    for n in notices:  # diversité : une combinaison (catégorie, département) une seule fois
        key = (n.category, tuple(n.departements[:1]))
        if key in seen or len(n.objet) < 25:
            continue
        seen.add(key)
        picked.append(n)
        if len(picked) == args.n:
            break

    draft = [
        {
            "id": f"Q{i:02d}",
            "question": "",
            "a_reformuler_depuis_objet": n.objet,
            "expected_doc_ids": [n.doc_id],
            "category": n.category,
            "departement": n.departements[:1],
            "url": n.url,
        }
        for i, n in enumerate(picked, 1)
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(draft, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(draft)} questions brouillon écrites dans {out}.")
    print("=> Remplissez chaque champ 'question' avec une reformulation métier (sans copier l'objet).")


if __name__ == "__main__":
    main()
