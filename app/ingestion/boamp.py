"""Parsing des avis BOAMP (API Open Data DILA / Opendatasoft Explore v2.1).

Un enregistrement BOAMP mélange des champs structurés (objet, acheteur,
département, dates…) et un champ ``donnees`` : un JSON sérialisé en chaîne
dont le schéma varie selon la famille d'avis (formulaires nationaux, MAPA,
eForms européens depuis 2024). Ce module transforme cette variété en un
``Notice`` homogène, découpé en sections sémantiques.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime

from app.ingestion.normalize import as_list, normalize_departement, normalize_text
from app.ingestion.pii import is_pii_key, scrub_text

BOAMP_URL = "https://www.boamp.fr/pages/avis/?q=idweb:{idweb}"
_CPV_RE = re.compile(r"^\d{8}(-\d)?$")
_MIN_LEAF_CHARS = 20
_MAX_DETAIL_CHARS = 12_000  # borne de sécurité par avis (avis géants = bruit)


@dataclass
class Notice:
    doc_id: str
    objet: str
    acheteur: str
    departements: list[str]
    type_marche: list[str]
    descripteurs: list[str]
    cpv: list[str]
    nature: str
    procedure: str
    famille: str
    date_parution: str | None
    date_limite: str | None
    url: str
    criteres: str
    sections: list[tuple[str, str]] = field(default_factory=list)

    @property
    def category(self) -> str:
        return self.type_marche[0].upper() if self.type_marche else "NON_PRECISE"

    @property
    def date_limite_ts(self) -> float | None:
        if not self.date_limite:
            return None
        try:
            return datetime.fromisoformat(self.date_limite.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None

    def content_hash(self) -> str:
        """Empreinte du contenu : permet l'ingestion incrémentale (on saute l'inchangé)."""
        blob = json.dumps([self.objet, self.date_limite, self.sections], ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _get(rec: dict, key: str) -> object:
    """Accès insensible à la casse (l'API expose ``donnees`` ou ``DONNEES``)."""
    if key in rec:
        return rec[key]
    lower = {k.lower(): v for k, v in rec.items()}
    return lower.get(key.lower())


def _load_json_field(value: object) -> object:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str) and value.strip().startswith(("{", "[")):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None
    return None


def _walk(obj: object, path: tuple[str, ...] = ()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, (*path, str(k)))
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, path)
    else:
        yield path, obj


def extract_cpv(donnees: object) -> list[str]:
    """Les CPV ne sont pas une colonne de l'API : ils sont enfouis dans ``donnees``.

    Formulaires nationaux : chemins contenant 'CPV'. eForms : 'ItemClassificationCode'.
    On vérifie le chemin car des nombres à 8 chiffres existent aussi (montants, ids).
    """
    found: list[str] = []
    for path, value in _walk(donnees):
        joined = "/".join(path).upper()
        if ("CPV" in joined or "ITEMCLASSIFICATIONCODE" in joined) and _CPV_RE.match(str(value)):
            code = str(value)[:8]
            if code not in found:
                found.append(code)
    return found


def _humanize(key: str) -> str:
    key = re.sub(r"^(cbc|cac|efac|efbc|efext)[:_]", "", key, flags=re.IGNORECASE)
    key = re.sub(r"([a-z])([A-Z])", r"\1 \2", key).replace("_", " ").strip()
    return key[:1].upper() + key[1:] if key else "Détails"


def extract_detail_sections(donnees: object) -> list[tuple[str, str]]:
    """Regroupe les feuilles textuelles de ``donnees`` par rubrique (2e niveau du chemin).

    - les clés de contact (PII) sont ignorées et les PII résiduelles masquées ;
    - les doublons et les valeurs trop courtes (codes, booléens) sont écartés.
    """
    grouped: dict[str, list[str]] = {}
    seen: set[str] = set()
    total = 0
    for path, value in _walk(donnees):
        if not isinstance(value, str) or any(is_pii_key(p) for p in path):
            continue
        text = normalize_text(value)
        if len(text) < _MIN_LEAF_CHARS or not re.search(r"[A-Za-zÀ-ÿ]{3}", text):
            continue
        if text in seen:
            continue
        seen.add(text)
        # Rubrique = clé parente de la feuille (ex. 'description', 'lots', 'conditions').
        rubric = _humanize(path[-2] if len(path) > 1 else (path[0] if path else "Détails"))
        grouped.setdefault(rubric, []).append(scrub_text(text))
        total += len(text)
        if total > _MAX_DETAIL_CHARS:
            break
    return [(name, "\n".join(parts)) for name, parts in grouped.items()]


def _criteres_to_text(value: object) -> str:
    parsed = _load_json_field(value)
    if parsed is None:
        return normalize_text(value)
    leaves = [normalize_text(v) for _, v in _walk(parsed) if isinstance(v, (str, int, float))]
    return "; ".join(leaf for leaf in leaves if leaf)


def build_synthesis(n: Notice) -> str:
    """Section 'Fiche synthèse' construite à partir des champs structurés."""
    lines = [
        f"Objet : {n.objet}",
        f"Acheteur public : {n.acheteur or 'non précisé'}",
        f"Département(s) : {', '.join(n.departements) or 'non précisé'}",
        f"Type de marché : {', '.join(n.type_marche) or 'non précisé'}",
        f"Descripteurs : {', '.join(n.descripteurs) or 'non précisé'}",
        f"Procédure : {n.procedure or 'non précisée'}",
        f"Nature de l'avis : {n.nature or 'non précisée'}",
        f"Date de parution : {n.date_parution or 'non précisée'}",
        f"Date limite de réponse : {n.date_limite or 'non précisée'}",
    ]
    if n.cpv:
        lines.append(f"Codes CPV : {', '.join(n.cpv)}")
    if n.criteres:
        lines.append(f"Critères d'attribution : {n.criteres}")
    return "\n".join(lines)


def parse_record(rec: dict) -> Notice | None:
    """Transforme un enregistrement brut de l'API en ``Notice``. Retourne None si inexploitable."""
    idweb = normalize_text(_get(rec, "idweb"))
    objet = scrub_text(normalize_text(_get(rec, "objet")))
    if not idweb or not objet:
        return None

    donnees = _load_json_field(_get(rec, "donnees"))
    deps = [d for d in (normalize_departement(x) for x in as_list(_get(rec, "code_departement")))
            if d]
    notice = Notice(
        doc_id=idweb,
        objet=objet,
        acheteur=normalize_text(_get(rec, "nomacheteur")),
        departements=deps,
        type_marche=[t.upper() for t in as_list(_get(rec, "type_marche"))],
        descripteurs=[normalize_text(d) for d in as_list(_get(rec, "descripteur_libelle"))],
        cpv=extract_cpv(donnees) if donnees is not None else [],
        nature=normalize_text(_get(rec, "nature_libelle")),
        procedure=normalize_text(_get(rec, "procedure_libelle") or _get(rec, "type_procedure")),
        famille=normalize_text(_get(rec, "famille_libelle") or _get(rec, "famille")),
        date_parution=normalize_text(_get(rec, "dateparution")) or None,
        date_limite=normalize_text(_get(rec, "datelimitereponse")) or None,
        url=normalize_text(_get(rec, "url_avis")) or BOAMP_URL.format(idweb=idweb),
        criteres=scrub_text(_criteres_to_text(_get(rec, "criteres"))),
    )
    notice.sections = [("Fiche synthèse", build_synthesis(notice))]
    if donnees is not None:
        rubrics = extract_detail_sections(donnees)
        if rubrics:
            # Titres Markdown '### ' : le chunker coupe en priorité entre rubriques.
            details = "\n\n".join(f"### {name}\n{text}" for name, text in rubrics)
            notice.sections.append(("Détails de l'avis", details))
    return notice


def iter_raw_records(lines: list[str]):
    """Lit du JSONL (une notice par ligne) et ignore proprement les lignes corrompues."""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            yield None
            continue
        yield obj if isinstance(obj, dict) else None
