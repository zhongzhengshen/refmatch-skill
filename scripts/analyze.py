#!/usr/bin/env python3
"""RefMatch — Stage 1–3 orchestrator.

Reads a .docx, runs extract → citations → references → diff, and emits a
JSON document the host agent consumes. The script intentionally stops at
the diff — sourcing the missing citations is done by the agent, gated by
the user's explicit confirmation (the ★ gate described in SKILL.md).

Output shape (high level):
  - branch              "with_reflist" | "no_reflist"
  - stats               counts for each category
  - matched             ✅ exact matches (cit + ref pairs)
  - to_trace            ❌ unmatched citations, each with optional
                          `near_match_in_b` advisory
  - orphans             📋 reference entries that no citation pointed at
  - observations        mechanical "things worth pointing out" — derived
                          from to_trace near-matches, suspect James-style
                          year-cluster cases, etc.
  - ref_parse_errors    entries that failed to parse, surfaced to the user
  - citation_parse_diagnostics
  - domain_fingerprint  top reference titles, for stage-2 search seeds

The categories are now strictly binary: ✅ vs ❌. The old ⚠️ category was
removed because year-off-by-one matches were over-merging real distinct
papers; the soft signal it captured lives in `observations` instead.
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import List, Dict, Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from extract import extract
from citations import extract_citations, dedupe_citations
from references import parse_reference_list, domain_fingerprint
from diff import diff


def _build_observations(
    to_trace_items: List[Dict[str, Any]],
    references: List[Any],
) -> List[Dict[str, Any]]:
    """Build one observation per to_trace item that has a meaningful signal.

    Priority within a single to_trace item:
      1. multi_year_same_surname — same surname has 2+ different years in B
         (richest signal: lists all candidate years so the user/agent can
         see if it's a year-typo vs a genuinely missing work).
      2. same_surname_different_year — exactly one B entry with same
         surname, different year.
      3. similar_surname_same_year — surname typo (edit distance 1-2),
         year exact.

    The agent renders these in the report's "几个观察" section as terse
    factual statements; any softer commentary is its own to add.
    """
    from diff import _normalize_surname

    # Index B by normalized surname for same-surname lookups.
    by_surname: Dict[str, List[Any]] = defaultdict(list)
    for r in references:
        by_surname[_normalize_surname(r.first_author_surname)].append(r)

    obs: List[Dict[str, Any]] = []
    for item in to_trace_items:
        cit = item["citation"]
        near = item.get("near_match_in_b")
        norm = _normalize_surname(cit["first_author_surname"])
        same_surname_refs = by_surname.get(norm, [])
        cit_label = f"{cit['first_author_surname']} {cit['year']}{cit['year_suffix']}"

        if len(same_surname_refs) >= 2:
            years = sorted({r.year + r.year_suffix for r in same_surname_refs})
            obs.append({
                "kind": "multi_year_same_surname",
                "citation_label": cit_label,
                "candidate_years_in_b": years,
                "summary": (
                    f"待溯源 `{cit_label}`：文后列表里 {cit['first_author_surname']} 有 "
                    f"{len(same_surname_refs)} 条但都不是 {cit['year']} 年"
                    f"（{', '.join(years)}）。可能是把年份记错了？"
                ),
            })
            continue

        if near and near["kind"] == "same_surname_different_year":
            ref = near["reference"]
            ref_label = f"{ref['first_author_surname']} {ref['year']}{ref['year_suffix']}"
            obs.append({
                "kind": "same_surname_different_year",
                "citation_label": cit_label,
                "candidate_label": ref_label,
                "year_diff": near["year_diff"],
                "summary": (
                    f"待溯源 `{cit_label}` 与文后 `{ref_label}` 同作者、年份差 "
                    f"{near['year_diff']}。可能是不同年份的两篇，也可能是年份手误，请确认。"
                ),
            })
            continue

        if near and near["kind"] in ("similar_surname_same_year", "similar_surname_same_year_suffix_off"):
            ref = near["reference"]
            ref_label = f"{ref['first_author_surname']} {ref['year']}{ref['year_suffix']}"
            obs.append({
                "kind": near["kind"],
                "citation_label": cit_label,
                "candidate_label": ref_label,
                "edit_distance": near["edit_distance"],
                "summary": (
                    f"待溯源 `{cit_label}` 与文后 `{ref_label}` 姓拼写差 "
                    f"{near['edit_distance']} 个字母、年份相同。疑似拼写手误，请确认。"
                ),
            })

    return obs


def run(docx_path: str) -> dict:
    extracted = extract(docx_path)

    citations_raw, cit_diagnostics = extract_citations(extracted.body_sentences)
    citations = dedupe_citations(citations_raw)

    references, ref_errors = parse_reference_list(extracted.reflist_paragraphs)

    diff_result = diff(citations, references)

    fingerprint = domain_fingerprint(references)
    has_reflist = extracted.has_reflist
    branch = "with_reflist" if has_reflist else "no_reflist"

    to_trace_dicts = [_split_context(item.to_dict()) for item in diff_result.to_trace]

    observations = _build_observations(to_trace_dicts, references)

    # Excerpt the start of body_text — typically captures title + abstract +
    # opening intro paragraphs, which is what the agent needs for the
    # topic-confirmation step in phase 2.
    excerpt = extracted.body_text[:3000]

    payload = {
        "branch": branch,
        "heading_matched": extracted.heading_matched,
        "title_guess": extracted.title_guess,
        "headings": extracted.headings,
        "paper_excerpt": excerpt,
        "stats": {
            "in_text_citations_unique": len(citations),
            "in_text_citations_occurrences": len(citations_raw),
            "ref_list_entries": len(references),
            "ref_list_parse_errors": len(ref_errors),
            "matched": len(diff_result.matched),
            "to_trace": len(diff_result.to_trace),
            "orphans": len(diff_result.orphans),
            "observations": len(observations),
        },
        "matched": [m.to_dict() for m in diff_result.matched],
        "to_trace": to_trace_dicts,
        "orphans": diff_result.orphans,
        "observations": observations,
        "ref_parse_errors": [e.to_dict() for e in ref_errors],
        "citation_parse_diagnostics": [d.to_dict() for d in cit_diagnostics],
        "domain_fingerprint": fingerprint,
    }
    return payload


def _split_context(to_trace_dict: dict) -> dict:
    """The dedup step packs multiple context sentences into a single string
    joined by '\\n'. Re-split into a list for cleaner JSON."""
    cit = to_trace_dict.get("citation", {})
    ctx = cit.get("context_sentence", "")
    cit = dict(cit)
    cit["context_sentences"] = ctx.split("\n") if ctx else []
    to_trace_dict = dict(to_trace_dict)
    to_trace_dict["citation"] = cit
    return to_trace_dict


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("docx", help="Path to input .docx")
    ap.add_argument("--out", help="Write JSON to this path (default: stdout)")
    ap.add_argument("--pretty", action="store_true", help="Indent JSON output")
    args = ap.parse_args()

    payload = run(args.docx)
    text = json.dumps(payload, ensure_ascii=False, indent=2 if args.pretty else None)

    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        s = payload["stats"]
        print(
            f"refmatch: branch={payload['branch']} "
            f"in_text={s['in_text_citations_unique']} "
            f"refs={s['ref_list_entries']} "
            f"matched={s['matched']} to_trace={s['to_trace']} "
            f"orphans={s['orphans']} observations={s['observations']}",
            file=sys.stderr,
        )
    else:
        print(text)


if __name__ == "__main__":
    main()
