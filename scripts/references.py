"""Reference list entry parsing (B set) — APA 7, lenient.

Input is messy by design: hand-typed entries, Google Scholar paste, mixed
DOI presence, occasional line-wrap mid-entry. We extract only the fields
needed for diff matching (first author surname + year + suffix) and for
showing the user context (title, container, DOI). Anything we can't parse
becomes a diagnostic that the analyze step surfaces — never silently drop.

The trade-off here is intentional: a stricter parser would reject more
entries as malformed, but the doc warns that silent drops are exactly the
failure mode that makes the diff lie. So we err on the side of "extract
whatever we can; flag what we can't."
"""

import re
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple, Dict, Any


# Year that lives inside parentheses near the start of an entry. Accepts:
#   (2020)            — basic
#   (2020a)           — with letter suffix for same-author-same-year
#   (n.d.) / (n. d.)  — no date
#   (in press)        — in press
#   (2017, February 13)  — news article / magazine with explicit date
#   (2017, March 4-6)    — conference proceedings with date range
#   (1998–2017)       — multi-year range (software manuals like Mplus,
#                       multi-volume works). Captured separately so diff
#                       can match a citation of either endpoint (or any
#                       year inside the span).
# The `y` group is the (start) year; `yend` is the optional range end; any
# trailing ", Month Day" is consumed but discarded.
ENTRY_YEAR_RE = re.compile(
    r"\(\s*"
    r"(?P<y>(?:1[5-9]\d{2}|20\d{2})[a-z]?|n\.?\s*d\.?|in\s+press)"
    r"(?P<yend>\s*[–—-]\s*(?:1[5-9]\d{2}|20\d{2}))?"
    r"(?:\s*,\s*[^)]{1,60})?"
    r"\s*\)",
    re.IGNORECASE,
)

# DOI: handles raw "10.xxxx/yyy", "doi:10.xxxx/yyy", "https://doi.org/10.xxxx/yyy".
DOI_URL_RE = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)(?P<doi>10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)",
    re.IGNORECASE,
)
DOI_BARE_RE = re.compile(r"\b(?P<doi>10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")

# A weak title-end heuristic: ". " followed by a capital letter or a digit,
# which usually marks the boundary between title and container/publisher.
TITLE_END_RE = re.compile(r"\.\s+(?=[A-Z\d])")


@dataclass
class Reference:
    first_author_surname: str
    all_authors_raw: str  # the raw chunk before the year, for display
    year: str
    year_suffix: str
    title: Optional[str]
    container_title: Optional[str]
    doi: Optional[str]
    raw_text: str
    year_range_end: Optional[str] = None  # end of a (1998–2017) span, if any

    def match_key(self) -> tuple:
        return (self.first_author_surname.lower(), self.year, self.year_suffix)

    def covers_year(self, y: str) -> bool:
        """True if `y` equals this reference's year, or falls inside its
        year range (e.g. a Mplus manual dated 1998–2017 covers a citation
        of 1998, 2017, or any edition year between)."""
        if y == self.year:
            return True
        if self.year_range_end and y.isdigit() and self.year.isdigit():
            return int(self.year) <= int(y) <= int(self.year_range_end)
        return False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RefParseError:
    raw_text: str
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _normalize_year(token: str) -> tuple[str, str]:
    token = token.strip().lower().replace(" ", "")
    if token.startswith("n.d") or token == "nd":
        return "n.d.", ""
    if token == "inpress":
        return "in press", ""
    if token[-1].isalpha():
        return token[:-1], token[-1]
    return token, ""


def _strip_trailing_initials(name: str) -> str:
    """Strip trailing initials from a surname block.

    Handles the common typo where the comma between surname and initials
    is omitted — "Tangney J. P." (should be "Tangney, J. P.") would
    otherwise be returned whole as the surname and never match a citation
    of "Tangney". We drop trailing single-capital tokens ("J.", "P.", or
    bare "J"). Particle names ("van der Berg") and group authors ("World
    Health Organization") are safe — none of their tokens are lone capitals.
    """
    tokens = name.split()
    while len(tokens) > 1 and re.fullmatch(r"[A-Z]\.?", tokens[-1]):
        tokens.pop()
    return " ".join(tokens)


def _extract_first_author_surname(authors_raw: str) -> str:
    """First author surname is the text before the first comma in APA style
    ('Smith, J. A., Brown, K., & ...'). For group authors there is no comma,
    so we return the whole trimmed chunk. In both cases we strip trailing
    initials, which catches the missing-comma typo ('Tangney J. P., &...')."""
    authors_raw = authors_raw.strip().rstrip(".,;")
    if not authors_raw:
        return ""
    # APA convention: "Surname, Initials". The first comma separates surname
    # from initials (or for groups, there is no comma at all).
    first_comma = authors_raw.find(",")
    if first_comma == -1:
        candidate = authors_raw  # group author or single token
    else:
        candidate = authors_raw[:first_comma].strip()
    return _strip_trailing_initials(candidate)


def _extract_title_and_container(after_year: str) -> tuple[Optional[str], Optional[str]]:
    """Heuristic: title is the first sentence-like chunk after the year. The
    bit after that and before the next strong boundary is the container.

    APA 7 puts the title after the year (no italics in plain text), followed
    by ". " and then the container (journal/publisher). Both are weak signals
    in messy text — we just need *something* useful for display.
    """
    text = after_year.lstrip(". ").strip()
    if not text:
        return None, None
    m = TITLE_END_RE.search(text)
    if not m:
        # Maybe the entry is title-only (e.g. a book chapter with no clear
        # container). Take everything up to the last period.
        return text.rstrip(".") or None, None
    title = text[: m.start()].strip().rstrip(".")
    rest = text[m.end():].strip()
    # Container ends at first ", volume(issue)" or first ". " of remaining.
    cont_m = re.search(r"[.,]\s+\d|\.\s+[A-Z]", rest)
    if cont_m:
        container = rest[: cont_m.start()].strip().rstrip(",.")
    else:
        container = rest.split(".")[0].strip().rstrip(",")
    return title or None, container or None


def parse_entry(raw: str) -> tuple[Optional[Reference], Optional[RefParseError]]:
    text = raw.strip()
    if not text:
        return None, None
    ym = ENTRY_YEAR_RE.search(text)
    if not ym:
        return None, RefParseError(raw_text=raw, reason="no year-in-parentheses found")

    authors_raw = text[: ym.start()].strip()
    if not authors_raw:
        return None, RefParseError(raw_text=raw, reason="no authors before year")

    first_author = _extract_first_author_surname(authors_raw)
    if not first_author:
        return None, RefParseError(raw_text=raw, reason="could not extract first author surname")

    year, suffix = _normalize_year(ym.group("y"))

    # Year range (1998–2017): pull the end year out of the yend group.
    year_range_end = None
    yend_raw = ym.groupdict().get("yend")
    if yend_raw:
        end_m = re.search(r"(?:1[5-9]\d{2}|20\d{2})", yend_raw)
        if end_m:
            year_range_end = end_m.group()

    after_year = text[ym.end():]

    doi_m = DOI_URL_RE.search(text) or DOI_BARE_RE.search(text)
    doi = doi_m.group("doi").rstrip(".,;") if doi_m else None

    title, container = _extract_title_and_container(after_year)

    return Reference(
        first_author_surname=first_author,
        all_authors_raw=authors_raw,
        year=year,
        year_suffix=suffix,
        title=title,
        container_title=container,
        doi=doi,
        raw_text=raw,
        year_range_end=year_range_end,
    ), None


# Some entries (review articles in psychology, genomics, etc.) have 15+
# co-authors before the year. The year-in-parens can be 300+ chars in. We
# scan up to ~800 chars so we don't misclassify those as continuations.
# False positives — a real continuation line that happens to contain a
# year-in-parens — are essentially nonexistent in APA-format lists.
_ENTRY_START_LOOKAHEAD = 800


def _looks_like_entry_start(text: str) -> bool:
    """A paragraph is the start of a new entry if it contains a year-in-
    parens near the beginning (within the first ~120 chars). Continuation
    lines almost never satisfy this, while real entries almost always do.

    This is more reliable than checking the first character, because
    surnames like 'van der Berg' or 'de Vries' start with a lowercase
    particle but are legitimate entry openers.
    """
    head = text[:_ENTRY_START_LOOKAHEAD]
    return bool(ENTRY_YEAR_RE.search(head))


def _stitch_wrapped_entries(paragraphs: List[str]) -> List[str]:
    """Re-join entries that span multiple paragraphs (hard returns mid-entry).

    Heuristic: a paragraph is a continuation if it does NOT have a year-in-
    parens near the start. False negatives (failing to merge) surface as
    a parse error to the user; false positives (merging two real entries)
    would corrupt both records, which is worse — so we err conservative.
    """
    if not paragraphs:
        return []
    out: List[str] = []
    for p in paragraphs:
        stripped = p.strip()
        if not stripped:
            continue
        if not out:
            out.append(stripped)
            continue
        if _looks_like_entry_start(stripped):
            out.append(stripped)
        else:
            out[-1] = out[-1].rstrip() + " " + stripped
    return out


def parse_reference_list(paragraphs: List[str]) -> Tuple[List[Reference], List[RefParseError]]:
    entries = _stitch_wrapped_entries(paragraphs)
    refs: List[Reference] = []
    errors: List[RefParseError] = []
    for raw in entries:
        ref, err = parse_entry(raw)
        if ref is not None:
            refs.append(ref)
        elif err is not None:
            errors.append(err)
    return refs, errors


def domain_fingerprint(refs: List[Reference], k: int = 10) -> List[str]:
    """Return up to k titles from the reference list, used downstream as a
    coarse domain signal when the agent searches for missing references.

    We pick titles that look most "content-bearing" — longer titles tend
    to carry more topical signal than 4-word book titles. This is a cheap
    heuristic; nothing depends on it being optimal.
    """
    titled = [r for r in refs if r.title]
    titled.sort(key=lambda r: len(r.title or ""), reverse=True)
    return [r.title for r in titled[:k] if r.title]
