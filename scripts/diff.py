"""Diff/matching layer.

User requirement: matching is **strict and binary**. ✅ requires the first
author surname to be normalized-equal AND year/suffix to match exactly.
Anything else — including off-by-one years that look like typos and
surname spellings that differ by one character — goes to ❌ to_trace.

Why so strict: papers by the same author across years are different
papers; a "year off by 1" is therefore not a typo, it's just a different
work. We don't want the matcher silently merging real distinct citations.

The "soft" information that used to live in the ⚠️ uncertain bucket is
not lost: for each ❌ we compute a `near_match_in_b` — the closest
B-side candidate within editing distance 2, with reason — and surface it
as an "observation" the agent can include in its report. Classification
stays binary; observations are advisory.
"""

import unicodedata
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional

from citations import Citation
from references import Reference


# ── Levenshtein (small strings, ~10–30 chars typical) ──────────────────────


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if abs(len(a) - len(b)) > 4:
        return abs(len(a) - len(b))
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(
                curr[j - 1] + 1,
                prev[j] + 1,
                prev[j - 1] + cost,
            )
        prev = curr
    return prev[-1]


def _normalize_surname(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


# ── Result types ───────────────────────────────────────────────────────────


@dataclass
class Match:
    citation: Dict[str, Any]
    reference: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ToTraceItem:
    citation: Dict[str, Any]
    near_match_in_b: Optional[Dict[str, Any]]  # advisory, may be None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DiffResult:
    matched: List[Match]
    to_trace: List[ToTraceItem]
    orphans: List[Dict[str, Any]]


# ── Near-match helper (used for observations on to_trace items) ────────────


def _year_diff(a: str, b: str) -> Optional[int]:
    if a == b:
        return 0
    if not (a.isdigit() and b.isdigit()):
        return None
    return abs(int(a) - int(b))


def _find_near_match(
    citation: Citation,
    references: List[Reference],
    ref_norm: List[str],
) -> Optional[Dict[str, Any]]:
    """For an unmatched citation, find the most informative B-side candidate
    (if any) so the agent can surface it as an observation.

    Two interesting cases:
      * "same_surname_different_year" — surname normalized-equal, year is
        numerically close (≤ 5 years apart). The Schoen 2021 vs Schoen 2022
        case in the test paper. The smaller the year gap, the higher the
        signal.
      * "similar_surname_same_year" — surname differs by 1–2 chars, year
        identical. Classic surname typo (Smyth vs Smith).

    Returns the best single candidate (or None). We don't return a list —
    the observation section in the report is meant to be terse.
    """
    cit_norm = _normalize_surname(citation.first_author_surname)
    best: Optional[tuple] = None  # (priority, candidate_dict)
    for ref, rn in zip(references, ref_norm):
        edit = _levenshtein(cit_norm, rn)
        if edit > 2:
            continue
        yd = _year_diff(citation.year, ref.year)
        # Skip if both edit and year-diff put us into "definitely matched"
        # territory — that should have been ✅ classified by the caller.
        if edit == 0 and yd == 0 and citation.year_suffix == ref.year_suffix:
            continue
        if edit == 0 and yd is not None and yd <= 5:
            # Lower yd is better. Same-surname-different-year case.
            priority = (0, yd)
            kind = "same_surname_different_year"
        elif 1 <= edit <= 2 and yd == 0 and citation.year_suffix == ref.year_suffix:
            # Surname typo, year exact.
            priority = (1, edit)
            kind = "similar_surname_same_year"
        elif 1 <= edit <= 2 and yd == 0:
            # Surname typo plus suffix mismatch — still suggestive.
            priority = (2, edit)
            kind = "similar_surname_same_year_suffix_off"
        else:
            continue
        cand = {
            "reference": ref.to_dict(),
            "kind": kind,
            "edit_distance": edit,
            "year_diff": yd if yd is not None else None,
        }
        if best is None or priority < best[0]:
            best = (priority, cand)
    return best[1] if best else None


# ── Core matcher ───────────────────────────────────────────────────────────


def diff(citations: List[Citation], references: List[Reference]) -> DiffResult:
    matched: List[Match] = []
    to_trace: List[ToTraceItem] = []
    used_ref_keys: set = set()

    ref_norm = [_normalize_surname(r.first_author_surname) for r in references]

    for cit in citations:
        cit_norm = _normalize_surname(cit.first_author_surname)
        exact_idx: Optional[int] = None
        for i, ref in enumerate(references):
            if ref_norm[i] != cit_norm:
                continue
            # Year must match exactly, OR fall inside the reference's year
            # range (e.g. a manual dated 1998–2017 matches a cite of either
            # endpoint). For a plain single-year reference covers_year is
            # just equality.
            if not ref.covers_year(cit.year):
                continue
            # Suffix must still match exactly — but a range reference never
            # carries a suffix, so don't block a range match on it.
            if ref.year_range_end is None and ref.year_suffix != cit.year_suffix:
                continue
            exact_idx = i
            break

        if exact_idx is not None:
            matched.append(Match(
                citation=cit.to_dict(),
                reference=references[exact_idx].to_dict(),
            ))
            used_ref_keys.add(exact_idx)
            continue

        # No exact match — to_trace, with optional near-match advisory.
        near = _find_near_match(cit, references, ref_norm)
        to_trace.append(ToTraceItem(citation=cit.to_dict(), near_match_in_b=near))

    orphans = [
        references[i].to_dict()
        for i in range(len(references))
        if i not in used_ref_keys
    ]

    return DiffResult(matched=matched, to_trace=to_trace, orphans=orphans)
