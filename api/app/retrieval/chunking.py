"""Text cleaning and chunking of first aid protocol documents (Sprint 2 ingestion).

This module is pure text processing: it never opens a PDF and has no third-party
dependency, so it is fully unit tested. ``scripts/build_chunks.py`` extracts the
page texts with ``pypdf`` and calls :func:`chunk_document`.

Pipeline for one document::

    pages (text per page)
      -> clean_page()        normalise unicode, drop page numbers / running headers
      -> split_sections()    cut at fiche headers such as "[02PR01 / 07-2026] PSC Hémorragies"
      -> split_units()       group lines into paragraphs / bullet items
      -> pack_units()        build chunks of ~max_chars with a small overlap
      -> Chunk               text + metadata (source, section, category, pages)

Every chunk text starts with a short context header ("PSC - Hémorragies") so
that its embedding carries the topic even when the chunk itself only says
"maintenir la compression".
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass

# Fixed namespace so that chunk ids are deterministic: re-running the ingestion
# on unchanged documents produces the same ids (idempotent upserts in Qdrant).
CHUNK_NAMESPACE = uuid.UUID("5b0f8a8e-2c4f-4a53-9a43-3e1f6f2a9c10")

GENERAL_CATEGORY = "general"

# "[02PR01 / 07-2026] PSC Hémorragies" (the header may be split over several lines).
FICHE_HEADER = re.compile(
    r"\[(?P<code>\d{2}[A-Z]{2}\d{2})\s*/\s*(?P<date>\d{2}-\d{4})\]\s*(?P<label>[A-Z]{2,4})\s*\n?\s*(?P<title>[^\n]+)"
)
BULLET = re.compile(r"^\s*(?:[•●▪◦\-–*]|o\s|\d+[.)]\s)")
SENTENCE_END = re.compile(r"[.!?:;]\s*$")
PAGE_NUMBER_LINE = re.compile(r"^\s*\d{1,4}\s*$")
HEADING_MAX_CHARS = 60
# A fiche title that ends with one of these words continues on the next line
# ("Désobstruction par" + "des compressions abdominales").
TITLE_CONTINUATION_WORDS = frozenset(
    {"à", "au", "aux", "de", "des", "du", "en", "et", "la", "le", "les", "par", "pour"}
)


@dataclass(frozen=True)
class Page:
    number: int  # 1-based page number in the PDF
    text: str


@dataclass(frozen=True)
class Section:
    code: str | None
    title: str | None
    pages: tuple[Page, ...]


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source_id: str
    source_title: str
    language: str
    section_code: str | None
    section_title: str | None
    fiche_type: str | None  # "PR" procedure, "FT" technique, "AC" knowledge; None outside fiches
    category: str
    page_start: int
    page_end: int
    chunk_index: int
    text: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


# --------------------------------------------------------------------------- cleaning


def clean_page(text: str, drop_patterns: Sequence[re.Pattern[str]] = ()) -> str:
    """Normalise one page of extracted text.

    * NFKC turns ligatures ("ﬁ" -> "fi") and non-breaking spaces into plain characters.
    * Trailing spaces are removed and runs of spaces collapsed.
    * Lines that only hold a page number, or match a document-specific running
      header (``drop_patterns``), are removed.
    * Words hyphenated across a line break are joined ("compres-\\nsion" -> "compression").
    """
    text = unicodedata.normalize("NFKC", text)
    lines: list[str] = []
    for raw in text.splitlines():
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if not line or PAGE_NUMBER_LINE.match(line):
            lines.append("")
            continue
        if any(p.search(line) for p in drop_patterns):
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"(\w)-\n(\w)", r"\1\2", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


# --------------------------------------------------------------------------- sections


def split_sections(pages: Sequence[Page]) -> list[Section]:
    """Cut a document at its fiche headers.

    Text before the first header (or a whole document without headers) becomes a
    section with ``code=None``. A header in the middle of a page starts a new
    section on that same page.
    """
    sections: list[Section] = []
    code: str | None = None
    title: str | None = None
    current: list[Page] = []

    def flush() -> None:
        if any(p.text.strip() for p in current):
            sections.append(Section(code=code, title=title, pages=tuple(current)))

    for page in pages:
        cursor = 0
        for match in FICHE_HEADER.finditer(page.text):
            before = page.text[cursor : match.start()]
            if before.strip():
                current.append(Page(page.number, before))
            flush()
            code, title = match.group("code"), match.group("title").strip()
            current = []
            cursor = match.end()
            if title.split()[-1].casefold() in TITLE_CONTINUATION_WORDS:
                following = page.text[cursor:].lstrip("\n")
                next_line = following.split("\n", 1)[0]
                title = f"{title} {next_line.strip()}"
                cursor = len(page.text) - len(following) + len(next_line)
        rest = page.text[cursor:]
        if rest.strip():
            current.append(Page(page.number, rest))
    flush()
    return sections


def resolve_category(section: Section, mapping: Mapping[str, str], default: str = GENERAL_CATEGORY) -> str:
    """Category of a section from the manifest mapping.

    Keys may be a fiche code ("02PR01") or a fiche title ("Hémorragies"); the
    code is tried first because titles can repeat. Unmapped sections get ``default``.
    """
    if section.code and section.code in mapping:
        return mapping[section.code]
    if section.title:
        wanted = _fold(section.title)
        for key, category in mapping.items():
            if _fold(key) == wanted:
                return category
    return default


def _fold(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold().strip()


# --------------------------------------------------------------------------- chunking


@dataclass(frozen=True)
class _Unit:
    text: str
    page: int


def split_units(pages: Iterable[Page]) -> list[_Unit]:
    """Group lines into units: a paragraph, a bullet item, or a short heading.

    PDF extraction breaks lines at the page width, not at sentence ends. A unit
    ends when a line closes a sentence, when the next line is a bullet, or when a
    line is short and has no final punctuation (a heading like "Conduite à tenir").
    """
    units: list[_Unit] = []
    buffer: list[str] = []
    buffer_page = 0

    def flush() -> None:
        nonlocal buffer
        if buffer:
            units.append(_Unit(" ".join(buffer), buffer_page))
            buffer = []

    for page in pages:
        for line in page.text.splitlines():
            line = line.strip()
            if not line:
                flush()
                continue
            if BULLET.match(line) or (buffer and _is_heading(buffer[-1])):
                flush()
            if not buffer:
                buffer_page = page.number
            buffer.append(line)
            if SENTENCE_END.search(line):
                flush()
        flush()
    return units


def _is_heading(line: str) -> bool:
    return len(line) <= HEADING_MAX_CHARS and not SENTENCE_END.search(line) and not BULLET.match(line)


def pack_units(units: Sequence[_Unit], max_chars: int, overlap_chars: int) -> list[list[_Unit]]:
    """Greedily pack units into groups of at most ``max_chars`` characters.

    The last units of a group (up to ``overlap_chars``) are repeated at the start
    of the next one, so an instruction cut at a boundary keeps its context. A
    single unit longer than ``max_chars`` is kept whole rather than cut mid-sentence.
    """
    if max_chars <= 0 or overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("need max_chars > overlap_chars >= 0")
    groups: list[list[_Unit]] = []
    current: list[_Unit] = []
    size = 0
    for unit in units:
        length = len(unit.text) + 1
        if current and size + length > max_chars:
            groups.append(current)
            current = _tail(current, overlap_chars)
            size = sum(len(u.text) + 1 for u in current)
        current.append(unit)
        size += length
    if current and (not groups or current != _tail(groups[-1], overlap_chars)):
        groups.append(current)
    return groups


def _tail(units: Sequence[_Unit], budget: int) -> list[_Unit]:
    tail: list[_Unit] = []
    used = 0
    for unit in reversed(units):
        used += len(unit.text) + 1
        if used > budget:
            break
        tail.insert(0, unit)
    return tail


def chunk_document(
    *,
    source_id: str,
    source_title: str,
    short_name: str,
    language: str,
    pages: Sequence[Page],
    categories: Mapping[str, str] | None = None,
    default_category: str = GENERAL_CATEGORY,
    drop_patterns: Sequence[str] = (),
    max_chars: int = 1200,
    overlap_chars: int = 200,
    min_chars: int = 80,
) -> list[Chunk]:
    """Turn the raw page texts of one document into chunks with metadata."""
    patterns = [re.compile(p) for p in drop_patterns]
    cleaned = [Page(p.number, clean_page(p.text, patterns)) for p in pages]
    chunks: list[Chunk] = []
    for section in split_sections(cleaned):
        category = resolve_category(section, categories or {}, default_category)
        header = f"{short_name} - {section.title}" if section.title else short_name
        for group in pack_units(split_units(section.pages), max_chars, overlap_chars):
            body = "\n".join(u.text for u in group)
            if len(body) < min_chars:
                continue
            index = len(chunks)
            chunks.append(
                Chunk(
                    chunk_id=str(uuid.uuid5(CHUNK_NAMESPACE, f"{source_id}:{index}:{body}")),
                    source_id=source_id,
                    source_title=source_title,
                    language=language,
                    section_code=section.code,
                    section_title=section.title,
                    fiche_type=section.code[2:4] if section.code else None,
                    category=category,
                    page_start=group[0].page,
                    page_end=group[-1].page,
                    chunk_index=index,
                    text=f"{header}\n{body}",
                )
            )
    return chunks
