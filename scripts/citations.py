"""In-text citation extraction (A set) — APA 7.

Two citation forms are recognized:

  * Parenthetical: (Smith, 2020), (Smith & Lee, 2020), (Smith et al., 2020a),
    with optional page suffix, and `;`-separated multi-cites.
  * Narrative: Smith (2020), Smith and Lee (2020), Smith et al. (2020).

We deliberately stay regex-based and accept some recall loss on exotic
shapes (deeply nested parens, ambiguous group authors). The doc target is
≥95% recall on normal APA text; perfection would require a parser.

Each emitted Citation carries the sentence it lives in, so downstream
stages can show the user useful context without rereading the source.
"""

import re
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any

from extract import Sentence


# ── Building-block patterns ────────────────────────────────────────────────

# Year: 4 digits, optional letter suffix (2020a). Also "n.d." for no date.
# We accept years 1500–2099 to reject false positives like "in 12345 cases".
YEAR_RE = re.compile(r"\b(?:1[5-9]\d{2}|20\d{2})[a-z]?\b|\bn\.\s*d\.")

# An author surname token. Permissive enough to catch:
#   - "Smith", "O'Brien", "Lee-Chen", "García"
#   - Particle-prefixed names: "van der Berg", "de la Cruz" — handled by allowing
#     internal lowercase tokens between two capitalized parts.
# Group authors ("American Psychological Association") are matched as a run of
# capitalized words and folded into a single "surname" for matching purposes.
_NAME_TOKEN = r"[A-ZÀ-Ý][\w'’\-]*"
_PARTICLE = r"(?:de|del|della|der|den|ten|ter|van|von|la|le|du|di|da)"
# A surname may start with one or more lowercase particles ("van der Berg",
# "de la Cruz"). After that there must be at least one capitalized token.
# Internal particles between capitalized tokens are also allowed for
# multi-word surnames and group authors like "American Psychological
# Association".
SURNAME_RE = (
    rf"(?:{_PARTICLE}\s+)*"          # optional leading particles
    rf"{_NAME_TOKEN}"                # required capitalized token
    rf"(?:\s+(?:{_PARTICLE}\s+)?{_NAME_TOKEN})*"  # additional words
)

# Author block inside parentheses: surname, optional "& surname" or
# "et al." suffix. Group authors are absorbed by SURNAME_RE's "multi-word"
# allowance.
PAREN_AUTHOR_BLOCK = re.compile(
    rf"""
    ^\s*
    (?P<first>{SURNAME_RE})
    (?:
        \s*&\s*(?P<second>{SURNAME_RE})
      | \s+et\s+al\.?
    )?
    \s*$
    """,
    re.VERBOSE,
)

# Narrative author block: the conjunction between two authors may be "and"
# (the strict-APA narrative form) OR "&". Authors very commonly write the
# ampersand form in running text — "Brooks & Schweitzer (2011) found..." —
# even though APA reserves "&" for parenthetical citations. If we only
# accepted "and", the "&" form would lose its first author (we'd anchor on
# the year and only catch the surname closest to it), turning a two-author
# narrative cite into a phantom single-author one. So we accept both.
# Also recognizes Chinese "等" / "等人" as an "et al." alias — mixed
# English-author + Chinese-prose papers commonly write "Chen 等人 (2021)".
NARRATIVE_AUTHOR_BLOCK = re.compile(
    rf"""
    (?P<first>{SURNAME_RE})
    (?:
        (?:\s+and\s+|\s*&\s*)(?P<second>{SURNAME_RE})
      | \s+et\s+al\.?
      | \s*等\s*人?
    )?
    """,
    re.VERBOSE,
)

# Words that often sit directly in front of a narrative citation and get
# wrongly swallowed into a multi-word "first author" (e.g. "Following
# Goodman and Blum (1996)" → "Following Goodman"). These are sentence
# connectors, participles, and prepositions — never real surname leads.
# We strip them from the front of the first-author block. Particle names
# like "van der Berg" are unaffected: their leading tokens (van/der) are
# lowercase particles handled by SURNAME_RE, not entries here.
_LEADING_NONNAME = {
    "following", "using", "unlike", "like", "given", "per", "see",
    "although", "though", "while", "whereas", "since", "because",
    "here", "thus", "therefore", "hence", "however", "moreover",
    "furthermore", "additionally", "notably", "specifically", "recently",
    "indeed", "overall", "first", "second", "third", "fourth", "finally",
    "next", "then", "also", "both", "according", "compared", "consistent",
    "similarly", "likewise", "as", "with", "from", "after", "before",
    "during", "between", "the", "this", "these", "those", "in", "on",
    "at", "by", "of", "and", "for", "to", "but", "or", "nor", "yet", "so",
    "when", "where", "if", "unlike",
}


def _strip_possessive(name: str) -> str:
    """Remove a trailing possessive — "Schweitzer's" → "Schweitzer",
    "Jones'" → "Jones". Handles both straight (') and curly (’) quotes,
    which Word emits interchangeably. The surname goes into the match key,
    so a stray "'s" would otherwise make the citation miss its reference."""
    return re.sub(r"[’']s?$", "", name).strip()


def _clean_first_author(first_full: str) -> Optional[str]:
    """Strip leading non-name words, leading initials, and a trailing
    possessive from a narrative first-author block. Returns None if nothing
    nameworthy is left (e.g. the whole thing was "Following")."""
    first_full = _strip_leading_initials(first_full.strip())  # "R. Raskin" → "Raskin"
    words = first_full.split()
    while words and words[0].lower() in _LEADING_NONNAME:
        words = words[1:]
    if not words:
        return None
    return _strip_possessive(" ".join(words))

# A parenthesized group of citation-like content. We look for parens that
# contain at least one year-like token — that filters out parentheticals
# such as "(see Figure 1)" or "(p < .05)".
PAREN_GROUP = re.compile(r"\(([^()]{1,300}?)\)")

# Page suffix: ", p. 23" / ", pp. 23–25" / ", pp. 23, 27".
PAGE_RE = re.compile(r",\s*pp?\.\s*([\d\-–,\s]+)")

# Leading initials before a surname: "R. Raskin", "R. N. Raskin". Some
# authors put initials in the in-text citation to disambiguate two first
# authors who share a surname (e.g. R. Raskin vs. N. Raskin). The match key
# is the surname, so a leading "R." would otherwise break the match — and in
# practice the author block fails to parse entirely. We strip 1–4 leading
# single-capital-plus-period tokens, but only when a capitalized surname
# follows. Multi-letter abbreviations like "St." (St. Clair) are not single
# capitals, so they're left intact.
_LEADING_INITIALS_RE = re.compile(r"^(?:[A-ZÀ-Ý]\.\s*){1,4}(?=[A-ZÀ-Ý])")


def _strip_leading_initials(text: str) -> str:
    return _LEADING_INITIALS_RE.sub("", text, count=1).strip()

# Year-token scanner for a single parenthetical chunk. Matches, in order:
#   - a full year with optional suffix: "2002", "2003a"
#   - "n.d." / "n. d."
#   - a BARE suffix letter that continues a prior year: in
#     "Crocker et al., 2002, 2003a, b" the lone "b" means "2003b" (the
#     numeric year is inherited from the most recent full year). APA lets
#     authors compress same-year clusters this way.
# The bare-suffix alternative is deliberately narrow — the letter must be
# a standalone token terminated by a comma / semicolon / close-paren / end
# of chunk — so prose like "(Smith, 2020, a landmark study)" doesn't get a
# phantom "2020a" citation, and a page marker like ", p. 23" isn't mistaken
# for a suffix.
_YEAR_TOKEN_RE = re.compile(
    r"\b(?P<year>1[5-9]\d{2}|20\d{2})(?P<suf>[a-z])?\b"
    r"|(?P<nd>\bn\.\s*d\.)"
    r"|,\s*(?P<bare>[a-z])(?=\s*[,;)]|\s*$)"
)


# ── Data types ─────────────────────────────────────────────────────────────


@dataclass
class Citation:
    author_surnames: List[str]
    first_author_surname: str
    year: str  # e.g. "2020" or "n.d."
    year_suffix: str  # e.g. "a", or ""
    is_et_al: bool
    expected_author_count: str  # "1", "2", "≥3"
    page: Optional[str]
    context_sentence: str
    raw_text: str
    kind: str  # "parenthetical" or "narrative"

    def match_key(self) -> tuple:
        """Key used for de-duplicating within A and matching against B."""
        return (self.first_author_surname.lower(), self.year, self.year_suffix)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ParseDiagnostic:
    """Used to flag suspicious text we couldn't confidently parse."""
    text: str
    sentence: str
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ── Helpers ────────────────────────────────────────────────────────────────


def _normalize_year(token: str) -> tuple[str, str]:
    """Return (year, suffix). 'n.d.' has empty suffix."""
    token = token.strip().replace(" ", "")
    if token.startswith("n.d"):
        return "n.d.", ""
    if token[-1].isalpha():
        return token[:-1], token[-1]
    return token, ""


def _expected_count(et_al: bool, two_authors: bool) -> str:
    if et_al:
        return "≥3"
    if two_authors:
        return "2"
    return "1"


def _parse_author_block(text: str, narrative: bool) -> Optional[Dict[str, Any]]:
    """Parse the author portion of a citation. Returns None if it doesn't
    look like an author block (so the caller can drop the candidate)."""
    text = _strip_leading_initials(text.strip())  # "R. Raskin et al." → "Raskin et al."
    pattern = NARRATIVE_AUTHOR_BLOCK if narrative else PAREN_AUTHOR_BLOCK
    m = pattern.match(text) if not narrative else pattern.fullmatch(text)
    if not m:
        return None
    first = m.group("first").strip()
    second = m.groupdict().get("second")
    et_al = " et al" in text.lower()
    surnames = [first]
    if second:
        surnames.append(_strip_leading_initials(second.strip()))
    return {
        "first": first,
        "surnames": surnames,
        "et_al": et_al,
        "two_authors": second is not None,
    }


def _parse_paren_chunk(
    chunk: str,
    sentence: str,
    diagnostics: List[ParseDiagnostic],
) -> List[Citation]:
    """Parse a single ;-separated chunk inside parens.

    Handles same-author year clusters including the compressed bare-suffix
    form: "Crocker et al., 2002, 2003a, b" expands to three citations —
    2002, 2003a, 2003b — with the lone "b" inheriting the year 2003.
    """
    chunk = chunk.strip()
    tokens = list(_YEAR_TOKEN_RE.finditer(chunk))
    if not tokens:
        return []  # Not a citation; e.g. "(see Figure 1)".

    authors_text = chunk[: tokens[0].start()].rstrip(", ").rstrip()
    parsed = _parse_author_block(authors_text, narrative=False)
    if parsed is None:
        diagnostics.append(ParseDiagnostic(
            text=chunk,
            sentence=sentence,
            reason="parenthetical group contains a year but author block did not parse",
        ))
        return []

    cits: List[Citation] = []
    last_numeric_year: Optional[str] = None
    for m in tokens:
        if m.group("year"):
            year = m.group("year")
            suffix = m.group("suf") or ""
            last_numeric_year = year
            token_end = m.end()
        elif m.group("nd"):
            year, suffix = "n.d.", ""
            token_end = m.end("nd")
        else:  # bare suffix — inherit the most recent numeric year
            if last_numeric_year is None:
                continue
            year = last_numeric_year
            suffix = m.group("bare")
            token_end = m.end("bare")

        # Page only attaches to the year it follows.
        rest = chunk[token_end:]
        page_m = PAGE_RE.match(rest)
        page = page_m.group(1).strip() if page_m else None
        cits.append(Citation(
            author_surnames=parsed["surnames"],
            first_author_surname=parsed["first"],
            year=year,
            year_suffix=suffix,
            is_et_al=parsed["et_al"],
            expected_author_count=_expected_count(parsed["et_al"], parsed["two_authors"]),
            page=page,
            context_sentence=sentence,
            raw_text=chunk,
            kind="parenthetical",
        ))
    return cits


def _scan_parenthetical(
    sentence_text: str,
    diagnostics: List[ParseDiagnostic],
) -> tuple[List[Citation], List[tuple[int, int]]]:
    """Find all parenthesized citation groups in a sentence.

    Returns (citations, consumed_spans). `consumed_spans` is the list of
    (start, end) for parens that actually parsed as citations — narrative
    scan uses this to avoid double-counting. Parens that contained only a
    year (like "(2020)" attached to a narrative citation) are NOT consumed
    here; they belong to narrative scan.
    """
    out: List[Citation] = []
    consumed: List[tuple[int, int]] = []
    for m in PAREN_GROUP.finditer(sentence_text):
        content = m.group(1)
        if not YEAR_RE.search(content):
            continue
        before_first_year = YEAR_RE.split(content, maxsplit=1)[0].strip(" ,;")
        if not before_first_year:
            # Just a year (or "n.d.") inside parens — narrative tail.
            continue
        cits_before = len(out)
        for chunk in content.split(";"):
            out.extend(_parse_paren_chunk(chunk, sentence_text, diagnostics))
        if len(out) > cits_before:
            consumed.append((m.start(), m.end()))
    return out, consumed


def _scan_narrative(
    sentence_text: str,
    already_in_parens: List[tuple[int, int]],
    diagnostics: List[ParseDiagnostic],
) -> List[Citation]:
    """Find narrative citations: Author (year), Author and Author (year),
    Author et al. (year).

    We anchor on a year-in-parens and look back for an author block. The
    `already_in_parens` list lets us skip year tokens that are part of a
    parenthetical citation we already parsed.
    """
    out: List[Citation] = []
    # Find every `(YEAR[suffix])` or `(n.d.)` and inspect what precedes it.
    year_paren = re.compile(r"\((?P<y>(?:1[5-9]\d{2}|20\d{2})[a-z]?|n\.\s*d\.)\)")
    for m in year_paren.finditer(sentence_text):
        if any(s <= m.start() < e for s, e in already_in_parens):
            continue
        # Look back up to ~80 chars for an author block.
        window_start = max(0, m.start() - 80)
        window = sentence_text[window_start:m.start()]
        # We want the rightmost author block whose match end aligns with the
        # opening "(" — i.e. immediately precedes the year paren.
        candidates = list(NARRATIVE_AUTHOR_BLOCK.finditer(window))
        if not candidates:
            continue
        # Pick the candidate whose end is closest to m.start() (allow only
        # whitespace between).
        best = None
        for c in candidates:
            tail = window[c.end():]
            if tail.strip() == "":
                best = c
                break
        if best is None:
            continue

        # Clean the first-author block: strip leading non-name words
        # ("Following Goodman ..." → "Goodman") and any trailing possessive
        # ("Smith's" → "Smith"). Returns None if nothing nameworthy remains.
        first = _clean_first_author(best.group("first").strip())
        if first is None:
            continue

        year, suffix = _normalize_year(m.group("y"))
        block_text = window[best.start():best.end()]
        et_al = ("et al" in block_text.lower()) or ("等" in block_text)
        second_raw = best.groupdict().get("second")
        second = _strip_possessive(second_raw.strip()) if second_raw else None
        surnames = [first] + ([second] if second else [])
        out.append(Citation(
            author_surnames=surnames,
            first_author_surname=first,
            year=year,
            year_suffix=suffix,
            is_et_al=et_al,
            expected_author_count=_expected_count(et_al, second is not None),
            page=None,
            context_sentence=sentence_text,
            raw_text=window[best.start():] + sentence_text[m.start():m.end()],
            kind="narrative",
        ))
    return out


# ── Public API ─────────────────────────────────────────────────────────────


def extract_citations(sentences: List[Sentence]) -> tuple[List[Citation], List[ParseDiagnostic]]:
    diagnostics: List[ParseDiagnostic] = []
    all_cits: List[Citation] = []
    for sent in sentences:
        paren_cits, consumed_spans = _scan_parenthetical(sent.text, diagnostics)
        all_cits.extend(paren_cits)
        all_cits.extend(_scan_narrative(sent.text, consumed_spans, diagnostics))
    return all_cits, diagnostics


def dedupe_citations(cits: List[Citation]) -> List[Citation]:
    """Collapse multiple occurrences of the same citation (same match key)
    into one record while accumulating all the context sentences. The first
    occurrence's raw_text/kind/page is kept as canonical."""
    by_key: Dict[tuple, Citation] = {}
    contexts: Dict[tuple, List[str]] = {}
    for c in cits:
        k = c.match_key()
        if k not in by_key:
            by_key[k] = c
            contexts[k] = [c.context_sentence]
        else:
            if c.context_sentence not in contexts[k]:
                contexts[k].append(c.context_sentence)
    # Re-emit with context_sentence holding a joined list.
    out: List[Citation] = []
    for k, c in by_key.items():
        all_ctx = contexts[k]
        # Stash the joined list on context_sentence as a `\n` separated
        # string; analyze.py turns it into a JSON array for the agent.
        c.context_sentence = "\n".join(all_ctx)
        out.append(c)
    return out
