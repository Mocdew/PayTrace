"""Fuzzy text helpers for matching mangled payment references."""
from __future__ import annotations

import re

NAME_STOPWORDS = {"LTD", "INC", "LLC", "CO", "AND", "THE"}


def compact(text: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


def digit_runs(text: str | None, min_len: int = 3) -> list[str]:
    return re.findall(r"\d{%d,}" % min_len, text or "")


def osa_distance(a: str, b: str) -> int:
    """Edit distance that counts swapping two neighbouring characters as one edit."""
    rows = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        rows[i][0] = i
    for j in range(len(b) + 1):
        rows[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[-1][-1]


def ref_similarity(target_digits: str, text: str | None) -> tuple[float, str]:
    """How closely any number in ``text`` resembles ``target_digits``.

    Returns (score 0..1, kind) where kind is exact | prefix | typo | none.
    """
    best, kind = 0.0, "none"
    for run in digit_runs(text, 4):
        if run == target_digits:
            return 1.0, "exact"
        if target_digits.startswith(run):
            score, k = 0.45 + 0.35 * len(run) / len(target_digits), "prefix"
        elif len(run) == len(target_digits):
            d = osa_distance(run, target_digits)
            score, k = (0.85, "typo") if d == 1 else (0.0, "none")
        else:
            score, k = 0.0, "none"
        if score > best:
            best, kind = score, k
    return best, kind


def name_tokens(name: str | None) -> list[str]:
    return [t for t in re.findall(r"[A-Z]{2,}", (name or "").upper()) if t not in NAME_STOPWORDS]


def name_similarity(name: str | None, *texts: str | None) -> float:
    """Share of the name's words that appear (possibly truncated) in the texts."""
    wanted = name_tokens(name)
    if not wanted:
        return 0.0
    joined = " ".join(t or "" for t in texts).upper()
    seen = set(re.findall(r"[A-Z]{2,}", joined))
    squashed = compact(joined)
    hits = 0
    for w in wanted:
        if w in seen or w in squashed:
            hits += 1
        elif any(len(s) >= 3 and (w.startswith(s) or s.startswith(w)) for s in seen):
            hits += 1
        elif len(w) >= 4 and w[:4] in squashed:
            hits += 0.5
    return hits / len(wanted)
