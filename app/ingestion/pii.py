"""Garde-fou PII : les avis BOAMP contiennent des contacts nominatifs (e-mail, téléphone).

TenderScope ne conserve que les noms d'organisations (acheteurs publics).
Les données personnelles sont masquées AVANT vectorisation : elles ne peuvent
donc jamais être restituées par le LLM ni indexées dans Qdrant.
"""

from __future__ import annotations

import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Numéros français : 01 23 45 67 89 / 01.23.45.67.89 / +33 1 23 45 67 89
PHONE_RE = re.compile(r"(?<!\d)(?:\+33\s?|0033\s?|0)[1-9](?:[\s.\-]?\d{2}){4}(?!\d)")

# Clés JSON (DONNEES / GESTION) dont la valeur est une donnée personnelle de contact.
# Comparaison par MOTS de la clé (camelCase, '_', ':', '-') et non par sous-chaîne :
# sinon "datelimitereponse" (contient "tel") serait supprimé à tort -> bug observé
# sur les vraies données BOAMP et corrigé ici.
PII_TOKENS = {
    "mel",
    "mail",
    "email",
    "courriel",
    "tel",
    "telephone",
    "telefax",
    "fax",
    "portable",
    "contact",
    "contacts",
    "personne",
    "interlocuteur",
    "correspondant",
    "signataire",
    "prenom",
}
_TOKEN_SPLIT_RE = re.compile(r"[^A-Za-z]+|(?<=[a-z])(?=[A-Z])")
# Rétro-compatibilité : clés compactes fréquentes dans les formulaires nationaux.
_PII_COMPACT = {"nomcontact", "telcontact", "melcontact", "adressemail", "adressemel"}


def is_pii_key(key: str) -> bool:
    tokens = {t.lower() for t in _TOKEN_SPLIT_RE.split(str(key)) if t}
    return bool(tokens & PII_TOKENS) or str(key).lower() in _PII_COMPACT


def scrub_text(text: str) -> str:
    """Masque e-mails et numéros de téléphone dans un texte libre."""
    text = EMAIL_RE.sub("[EMAIL]", text)
    return PHONE_RE.sub("[TEL]", text)


def scrub_record(obj: object) -> object:
    """Retire récursivement les clés PII et masque les PII résiduelles (échantillon Git)."""
    if isinstance(obj, dict):
        return {k: scrub_record(v) for k, v in obj.items() if not is_pii_key(str(k))}
    if isinstance(obj, list):
        return [scrub_record(v) for v in obj]
    if isinstance(obj, str):
        return scrub_text(obj)
    return obj
