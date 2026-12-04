"""Normalisation textuelle robuste des avis BOAMP.

Problèmes réels rencontrés dans les données BOAMP :
- HTML échappé, parfois deux fois (``&amp;eacute;``) ;
- espaces insécables (U+00A0, U+202F) et caractères de contrôle ;
- apostrophes typographiques (’) mélangées aux apostrophes droites ;
- codes département sans zéro initial (``"7"`` au lieu de ``"07"``).
"""

from __future__ import annotations

import html
import re
import unicodedata

_SPACE_CHARS = {" ": " ", " ": " ", " ": " ", " ": " ", "﻿": ""}
_QUOTES = {"’": "'", "‘": "'", "“": '"', "”": '"', "«": '"', "»": '"'}
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAG_RE = re.compile(r"<[^>]{1,200}>")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def normalize_text(value: object) -> str:
    """Retourne un texte UTF-8 propre (NFC) en préservant les sauts de ligne et tableaux."""
    if value is None:
        return ""
    text = str(value)
    # Double désescape : certaines notices sont échappées deux fois.
    for _ in range(2):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    text = _TAG_RE.sub(" ", text)
    for src, dst in {**_SPACE_CHARS, **_QUOTES}.items():
        text = text.replace(src, dst)
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_RE.sub("", text)
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    return _MULTI_NEWLINE_RE.sub("\n\n", text).strip()


def normalize_departement(code: object) -> str | None:
    """'7' -> '07', '20A' -> '2A', '75' -> '75', '971' -> '971'."""
    if code is None:
        return None
    raw = str(code).strip().upper()
    if not raw:
        return None
    if raw in {"20A", "20B"}:
        return "2" + raw[-1]
    if raw.isdigit() and len(raw) == 1:
        return raw.zfill(2)
    return raw


def as_list(value: object) -> list[str]:
    """Les champs BOAMP sont tantôt des chaînes, tantôt des listes : on unifie en liste."""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if v is not None and str(v).strip()]
    text = str(value).strip()
    return [text] if text else []
