"""Check that every instruction of the structured protocols is quoted from its source PDF.

Usage (from the repository root, with the ``rag`` extra installed)::

    python scripts/check_protocol_steps.py

Quotes are compared after the same cleaning as the RAG chunks. Only the line
breaks, bullet marks, apostrophe style and footnote numbers may differ.
"""

from __future__ import annotations

import logging
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api"), str(ROOT / "scripts")]

from app.domain.protocols.library import get_library  # noqa: E402
from app.retrieval.chunking import clean_page  # noqa: E402
from build_chunks import DEFAULT_MANIFEST, PROTOCOLS_DIR, extract_pages, load_manifest  # noqa: E402

logging.getLogger("pypdf").setLevel(logging.ERROR)  # harmless notices about the PDF structure

BULLET = re.compile(r"(?:^|(?<=\s))[•§o]\s")
FOOTNOTE_CALL = re.compile(r"(?<=[^\W\d_])\d\b|(?<=\))\d\b")
FINAL_PUNCTUATION = " .;"


def normalise(text: str) -> str:
    text = clean_page(text).replace("’", "'")
    text = FOOTNOTE_CALL.sub("", BULLET.sub("", text))
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"\s+([;,.])", r"\1", text).strip().casefold()


@lru_cache
def pages_text(source_id: str, first: int, last: int) -> str:
    source = next(s for s in load_manifest(DEFAULT_MANIFEST) if s["id"] == source_id)
    pages = extract_pages(PROTOCOLS_DIR / "sources" / source["file"], [first, last])
    return normalise("\n".join(p.text for p in pages))


def find_errors() -> tuple[int, list[str]]:
    """(number of quotes checked, quotes that are not in their source)."""
    checked, errors = 0, []

    def check(where: str, quote: str, source_id: str, first: int, last: int) -> None:
        nonlocal checked
        checked += 1
        if normalise(quote).rstrip(FINAL_PUNCTUATION) not in pages_text(source_id, first, last):
            errors.append(f"{where}: {quote}")

    for protocol in get_library():
        for step in protocol.steps:
            where = f"{protocol.category.value}/{step.id}"
            for quote in step.instructions:
                check(where, quote, protocol.source_id, protocol.page_start, protocol.page_end)
            for technique in step.techniques:
                for quote in technique.instructions:
                    check(where, quote, protocol.source_id, technique.page_start, technique.page_end)
            for rule in step.rule_sources:
                check(where, rule.quote, rule.source_id, rule.page, rule.page)
    return checked, errors


if __name__ == "__main__":
    total, problems = find_errors()
    for problem in problems:
        print(f"NOT IN SOURCE  {problem}")
    print(f"{total - len(problems)}/{total} quotes found in the source PDFs")
    raise SystemExit(1 if problems else 0)
