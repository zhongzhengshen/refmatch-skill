"""docx text extraction and body/reference-list splitting.

Reads .docx as a flat list of paragraphs, then locates the references
heading and cuts the document at that point. The heading match is
intentionally forgiving — papers in the wild come with many spellings.
"""

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from docx import Document


# Heading patterns: case-insensitive, allows surrounding whitespace/punctuation.
# We require the heading to occupy (essentially) its own paragraph so we don't
# mistake the word "References" appearing mid-sentence for the section break.
HEADING_PATTERNS = [
    re.compile(r"^\s*references?\s*$", re.IGNORECASE),
    re.compile(r"^\s*参\s*考\s*文\s*献\s*$"),
    re.compile(r"^\s*參\s*考\s*文\s*獻\s*$"),  # traditional Chinese
    re.compile(r"^\s*bibliography\s*$", re.IGNORECASE),
    re.compile(r"^\s*works\s+cited\s*$", re.IGNORECASE),
]


@dataclass
class Sentence:
    """A sentence with its position in the source body text."""
    text: str
    start: int  # char offset in body text
    end: int


@dataclass
class ExtractResult:
    body_text: str
    body_sentences: List[Sentence]
    reflist_paragraphs: List[str]  # one entry per paragraph in the references section
    has_reflist: bool
    heading_matched: Optional[str]  # the actual heading text we matched, for reporting
    headings: List[str]             # heading-styled paragraphs from the body
    title_guess: Optional[str]      # best-effort paper title (first heading or first non-empty para)


def _is_heading(text: str) -> bool:
    # Strip trailing punctuation so headings we added a period to (for the
    # sentence-splitter's benefit) still register here.
    stripped = text.strip().rstrip(".:：。")
    if not stripped:
        return False
    if len(stripped) > 40:
        return False
    return any(p.match(stripped) for p in HEADING_PATTERNS)


def _is_heading_style(paragraph) -> bool:
    """Inspect python-docx paragraph style to detect headings/titles. We
    want to drop these from the body so a section title like 'Introduction'
    doesn't bleed into the first sentence of the section. Body paragraphs
    rarely use Heading/Title styles.
    """
    style = (paragraph.style.name or "").lower() if paragraph.style else ""
    return style.startswith("heading") or style == "title" or style == "subtitle"


# Common section headings to skip when guessing the paper title — they're
# never the title, just the structural label of a section.
_SECTION_HEADING_NAMES = {
    "abstract", "摘要", "introduction", "引言", "前言",
    "method", "methods", "方法",
    "results", "结果",
    "discussion", "讨论",
    "conclusion", "conclusions", "结论",
    "references", "参考文献",
    "acknowledgments", "acknowledgements", "致谢",
    "appendix", "appendices", "附录",
    "keywords", "关键词",
    "title", "title page",
}


def _is_section_label(text: str) -> bool:
    clean = text.strip().rstrip(".:：。").lower()
    return clean in _SECTION_HEADING_NAMES


def read_paragraphs(docx_path: str) -> tuple[List[str], List[bool], List[str], Optional[str], List[str]]:
    """Return (paragraphs, is_heading_styled, headings, title_guess, table_texts).

    Body paragraphs and table contents are read SEPARATELY and serve
    different roles:

    - `paragraphs` (from `doc.paragraphs`) drive the body/reference-list
      split. Tables are kept out of this list on purpose: a stray
      "Reference" header cell in a results table must never be mistaken
      for the References-section heading.
    - `table_texts` (from `doc.tables`) are returned separately and feed
      ONLY in-text citation extraction. In standard APA layout, tables
      sit AFTER the References section, and a "scales used" table (Table 1)
      commonly cites its measures parenthetically in a Reference column —
      "(Hendin & Cheek, 1997)", "(Craig, 2001)", etc. Those are genuine
      in-text citations; ignoring tables made the cited works look
      unreferenced (a false positive). Table text never participates in
      heading detection or reference-entry parsing.

    Other returns:
    - `is_heading_styled`: parallel bool list, True for Heading/Title styles.
    - `headings`: heading-styled paragraph texts (for the topic summary).
    - `title_guess`: best-effort paper title.
    """
    doc = Document(docx_path)
    paras: List[str] = []
    is_heading: List[bool] = []
    headings: List[str] = []
    title_guess: Optional[str] = None
    first_nonempty: Optional[str] = None

    for p in doc.paragraphs:
        text = p.text
        if not text.strip():
            paras.append("")
            is_heading.append(False)
            continue
        styled = _is_heading_style(p)
        if styled:
            stripped = text.strip()
            headings.append(stripped)
            if title_guess is None and not _is_section_label(stripped):
                title_guess = stripped.rstrip(".:：")
            if not text.rstrip().endswith((".", "!", "?", "。", "！", "？", ":", "：")):
                text = text.rstrip() + "."
        else:
            if first_nonempty is None:
                first_nonempty = text.strip()
        paras.append(text)
        is_heading.append(styled)

    if title_guess is None and first_nonempty:
        title_guess = first_nonempty[:200]

    # Table cell texts — citation source only. Each non-empty cell paragraph
    # becomes its own chunk so a parenthetical cite in one cell doesn't bleed
    # into the next.
    table_texts: List[str] = []
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for cp in cell.paragraphs:
                    if cp.text.strip():
                        table_texts.append(cp.text.strip())

    return paras, is_heading, headings, title_guess, table_texts


def split_at_heading(
    paragraphs: List[str],
    is_heading_styled: List[bool],
) -> Tuple[List[str], List[str], Optional[str]]:
    """Walk the body paragraph list, return (body, reflist, matched_heading).

    Two-pass heading detection so that table noise (which doesn't reach
    this function any more) and casual "Reference" mentions can't displace
    the real References heading:

      Pass 1 — heading-styled match: a paragraph that is BOTH styled as a
               Heading AND whose text matches one of the heading patterns
               (References / 参考文献 / Bibliography / Works Cited). Pick
               the last such match.
      Pass 2 — plain-text fallback: only runs if pass 1 found nothing.
               Matches text alone, last-wins. Catches docs where the
               author typed the heading as plain text without applying a
               Heading style.

    If neither pass finds a heading, returns (paragraphs, [], None) —
    the no-reflist branch.
    """
    # Pass 1: heading style + matching text.
    last_idx = -1
    last_text: Optional[str] = None
    for i, (p, styled) in enumerate(zip(paragraphs, is_heading_styled)):
        if styled and _is_heading(p):
            last_idx = i
            last_text = p.strip()

    # Pass 2: text-only fallback, only if nothing in pass 1.
    if last_idx == -1:
        for i, p in enumerate(paragraphs):
            if _is_heading(p):
                last_idx = i
                last_text = p.strip()

    if last_idx == -1:
        return paragraphs, [], None
    return paragraphs[:last_idx], paragraphs[last_idx + 1:], last_text


# Sentence splitter: handles ., !, ?, 。, ！, ？ as terminators. Keeps the
# terminator with the sentence and skips common abbreviations that would
# otherwise cause false splits. Multi-token abbreviations like "et al."
# need a small lookbehind, hence the regex form.
ABBREV_PATTERNS = re.compile(
    r"(?:"
    r"(?:^|[\s(\[])"  # word boundary or open paren/bracket
    r"(?:Dr|Mr|Mrs|Ms|Prof|Fig|e\.g|i\.e|et\s+al|vs|etc|cf|p|pp|ed|eds|vol|no|ch|n\.d|St|Jr|Sr|approx|Co|Inc|Ltd)"
    r")$",
    re.IGNORECASE,
)


def _looks_like_abbreviation(text: str, period_idx: int) -> bool:
    """True if the period at period_idx is part of an abbreviation rather
    than a sentence end. We look at the ~12 chars preceding the period
    and match against known abbreviation tails.
    """
    window = text[max(0, period_idx - 12):period_idx]
    return bool(ABBREV_PATTERNS.search(window))


def split_sentences(text: str) -> List[Sentence]:
    """Split body text into sentences while remembering char offsets."""
    sentences: List[Sentence] = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in ".!?":
            if ch == "." and _looks_like_abbreviation(text, i):
                i += 1
                continue
            # Need following whitespace or end-of-text. "3.14" must not split.
            if i + 1 < n and not text[i + 1].isspace():
                i += 1
                continue
            end = i + 1
            sent_text = text[start:end].strip()
            if sent_text:
                sentences.append(Sentence(text=sent_text, start=start, end=end))
            start = end
            i = end
        elif ch in "。！？":
            end = i + 1
            sent_text = text[start:end].strip()
            if sent_text:
                sentences.append(Sentence(text=sent_text, start=start, end=end))
            start = end
            i = end
        else:
            i += 1
    tail = text[start:].strip()
    if tail:
        sentences.append(Sentence(text=tail, start=start, end=n))
    return sentences


def extract(docx_path: str) -> ExtractResult:
    paras, is_heading, headings, title_guess, table_texts = read_paragraphs(docx_path)
    body_paras, ref_paras, heading = split_at_heading(paras, is_heading)

    body_text = "\n\n".join(p for p in body_paras if p.strip())
    sentences = split_sentences(body_text)

    # Append each table cell as its own sentence so parenthetical citations
    # living in tables (e.g. a "scales used" table's Reference column, which
    # in APA layout sits after the References section) are captured as
    # in-text citations. Offsets continue past the body text; they're only
    # used for ordering, not for slicing back into body_text.
    offset = len(body_text)
    for cell in table_texts:
        sentences.append(Sentence(text=cell, start=offset, end=offset + len(cell)))
        offset += len(cell) + 1

    ref_entries = [p.strip() for p in ref_paras if p.strip()]

    # Body-section headings only (drop the References heading itself, which
    # is in `ref_paras`'s territory rather than the body).
    body_headings = [h for h in headings if not _is_heading(h)]

    return ExtractResult(
        body_text=body_text,
        body_sentences=sentences,
        reflist_paragraphs=ref_entries,
        has_reflist=heading is not None,
        heading_matched=heading,
        headings=body_headings,
        title_guess=title_guess,
    )
