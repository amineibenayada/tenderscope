"""Chunking récursif, structure-aware et table-aware.

Stratégie (justifiée dans docs/S2/strategie_chunking.md) :
1. le texte est d'abord découpé en blocs ; un tableau Markdown (lignes '|...|')
   est un bloc ATOMIQUE : il n'est jamais coupé au milieu d'une ligne ;
2. un tableau trop long est découpé par groupes de lignes en RÉPÉTANT l'en-tête ;
3. le texte libre est découpé récursivement : titres '### ' -> paragraphes ->
   lignes -> phrases -> mots (même logique que RecursiveCharacterTextSplitter) ;
4. les morceaux sont regroupés jusqu'à ``chunk_size`` tokens avec un
   recouvrement (overlap) de ``chunk_overlap`` tokens.

La taille est mesurée par une fonction ``length_fn`` injectée : en production
c'est le tokenizer du modèle d'embedding (taille exacte en tokens).
"""

from __future__ import annotations

import re
from collections.abc import Callable

LengthFn = Callable[[str], int]

SEPARATORS = ("\n### ", "\n\n", "\n", ". ", "; ", ", ", " ")
_TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}")


def approx_token_len(text: str) -> int:
    """Approximation sans dépendance : ~1 token pour 4 caractères en français."""
    return max(1, (len(text) + 3) // 4) if text else 0


def _split_blocks(text: str) -> list[tuple[str, str]]:
    """Sépare le texte en blocs ('table' | 'text') en préservant l'ordre."""
    blocks: list[tuple[str, str]] = []
    buffer: list[str] = []
    kind = "text"
    for line in text.split("\n"):
        line_kind = "table" if _TABLE_LINE_RE.match(line) else "text"
        if line_kind != kind and buffer:
            blocks.append((kind, "\n".join(buffer)))
            buffer = []
        kind = line_kind
        buffer.append(line)
    if buffer:
        blocks.append((kind, "\n".join(buffer)))
    return [(k, b) for k, b in blocks if b.strip()]


def _split_table(table: str, chunk_size: int, length_fn: LengthFn) -> list[str]:
    """Découpe un tableau trop long par lignes, en répétant l'en-tête dans chaque morceau."""
    if length_fn(table) <= chunk_size:
        return [table]
    lines = table.split("\n")
    header_len = 2 if len(lines) > 1 and _TABLE_SEP_RE.match(lines[1]) else 1
    header, rows = lines[:header_len], lines[header_len:]
    parts: list[str] = []
    current: list[str] = []
    for row in rows:
        candidate = "\n".join(header + current + [row])
        if current and length_fn(candidate) > chunk_size:
            parts.append("\n".join(header + current))
            current = []
        current.append(row)
    if current:
        parts.append("\n".join(header + current))
    return parts


def _recursive_pieces(
    text: str, chunk_size: int, length_fn: LengthFn, separators: tuple[str, ...]
) -> list[str]:
    """Retourne des morceaux <= chunk_size ; chaque morceau conserve son séparateur final."""
    if length_fn(text) <= chunk_size:
        return [text]
    for i, sep in enumerate(separators):
        if sep not in text:
            continue
        if sep == "\n### ":
            # Coupe AVANT chaque titre : le titre reste en tête de sa rubrique.
            pieces = re.split(r"(?=\n### )", text)
        else:
            raw = text.split(sep)
            pieces = [p + sep for p in raw[:-1]] + [raw[-1]]
        out: list[str] = []
        for piece in pieces:
            if not piece.strip():
                continue
            if length_fn(piece) <= chunk_size:
                out.append(piece)
            else:
                out.extend(_recursive_pieces(piece, chunk_size, length_fn, separators[i + 1 :]))
        return out
    # Dernier recours : coupe dure proportionnelle (mot géant, URL, etc.).
    ratio = max(1, int(len(text) * chunk_size / max(1, length_fn(text))))
    return [text[i : i + ratio] for i in range(0, len(text), ratio)]


def _merge(units: list[str], chunk_size: int, overlap: int, length_fn: LengthFn) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    for unit in units:
        candidate = "".join(current + [unit])
        if current and length_fn(candidate) > chunk_size:
            chunks.append("".join(current).strip())
            # Recouvrement : on reprend les derniers morceaux tant qu'ils tiennent dans l'overlap.
            tail: list[str] = []
            for prev in reversed(current):
                if length_fn("".join([prev] + tail)) > overlap:
                    break
                tail.insert(0, prev)
            current = tail
            while current and length_fn("".join(current + [unit])) > chunk_size:
                current.pop(0)
        current.append(unit)
    if current and "".join(current).strip():
        chunks.append("".join(current).strip())
    # Supprime les chunks réduits au seul recouvrement (doublons stricts consécutifs).
    deduped: list[str] = []
    for c in chunks:
        if not deduped or c != deduped[-1]:
            deduped.append(c)
    return deduped


def split_text(
    text: str,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
    length_fn: LengthFn = approx_token_len,
) -> list[str]:
    """Point d'entrée : découpe ``text`` en chunks de <= ``chunk_size`` tokens."""
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap doit être strictement inférieur à chunk_size")
    if not text or not text.strip():
        return []
    units: list[str] = []
    for kind, block in _split_blocks(text):
        if kind == "table":
            units.extend(t + "\n\n" for t in _split_table(block, chunk_size, length_fn))
        else:
            pieces = _recursive_pieces(block, chunk_size, length_fn, SEPARATORS)
            if pieces:
                pieces[-1] = pieces[-1].rstrip("\n") + "\n\n"
            units.extend(pieces)
    return _merge(units, chunk_size, chunk_overlap, length_fn)
