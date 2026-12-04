# TenderScope — raccourcis (Linux/macOS/WSL). Sous Windows, voir docs/GUIDE_DEMO.md.
.PHONY: install up down ps fetch ingest search bench-collections bench test lint

install:            ## Environnement virtuel + dépendances
	python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt

up:                 ## Démarre Qdrant + PostgreSQL
	docker compose up -d && docker compose ps

down:
	docker compose down

ps:
	docker compose ps

fetch:              ## Collecte 7 jours d'avis BOAMP (max 5000)
	python scripts/fetch_boamp.py --days 7 --max 5000

ingest:             ## Indexe le corpus (stratégie par défaut 512/64)
	python scripts/ingest.py

search:             ## Démo Top-5
	python scripts/search_test.py --query "maintenance du parc informatique et support utilisateurs"

bench-collections:  ## Construit les 2 collections du benchmark
	python scripts/ingest.py --collection tenderscope_c256 --chunk-size 256 --chunk-overlap 32 --recreate --skip-postgres
	python scripts/ingest.py --collection tenderscope_c512 --chunk-size 512 --chunk-overlap 64 --recreate --skip-postgres

bench:              ## Benchmark Recall@5 / MRR des 2 stratégies
	python scripts/benchmark_chunking.py --collections tenderscope_c256 tenderscope_c512

test:
	pytest -q

lint:
	ruff check .
