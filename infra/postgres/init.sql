-- TenderScope : schéma relationnel initial (exécuté au 1er démarrage du conteneur db)

CREATE TABLE IF NOT EXISTS avis (
    doc_id         TEXT PRIMARY KEY,              -- idweb BOAMP, ex. 26-100546
    objet          TEXT NOT NULL,
    acheteur       TEXT,
    departements   TEXT[] DEFAULT '{}',
    type_marche    TEXT[] DEFAULT '{}',
    descripteurs   TEXT[] DEFAULT '{}',
    cpv            TEXT[] DEFAULT '{}',
    nature         TEXT,
    procedure      TEXT,
    famille        TEXT,
    date_parution  TIMESTAMPTZ,
    date_limite    TIMESTAMPTZ,
    url            TEXT,
    content_hash   TEXT,
    created_at     TIMESTAMPTZ DEFAULT now(),
    updated_at     TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_avis_date_limite ON avis (date_limite);
CREATE INDEX IF NOT EXISTS idx_avis_departements ON avis USING GIN (departements);
CREATE INDEX IF NOT EXISTS idx_avis_cpv ON avis USING GIN (cpv);

-- Journal d'audit MLOps : une ligne par exécution de scripts/ingest.py
CREATE TABLE IF NOT EXISTS ingestion_runs (
    id               BIGSERIAL PRIMARY KEY,
    run_at           TIMESTAMPTZ DEFAULT now(),
    collection       TEXT NOT NULL,
    strategy         TEXT NOT NULL,
    embedding_model  TEXT NOT NULL,
    notices          INTEGER NOT NULL,
    chunks           INTEGER NOT NULL,
    duration_s       DOUBLE PRECISION,
    report           JSONB
);
