"""Step 1 of the RAG ingestion: PDF protocols -> chunks (JSON Lines).

Reads the corpus manifest ``data/protocols/sources.yaml``, extracts the text of
every document marked ``use: true`` with pypdf, cuts it into chunks with
``app.retrieval.chunking`` and writes one JSON object per line to
``data/protocols/build/chunks.jsonl`` (git-ignored, rebuilt at will).

Nothing is embedded or sent to Qdrant here: the output file can be opened and
reviewed before going further.

Usage (from the repository root, with the ``rag`` extra installed)::

    python scripts/build_chunks.py
    python scripts/build_chunks.py --max-chars 1000 --overlap 150
    python scripts/build_chunks.py --only psc-rtn-2026
"""

from __future__ import annotations

import argparse
import json
import logging
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.retrieval.chunking import Chunk, Page, chunk_document  # noqa: E402

PROTOCOLS_DIR = ROOT / "data" / "protocols"
DEFAULT_MANIFEST = PROTOCOLS_DIR / "sources.yaml"
DEFAULT_OUTPUT = PROTOCOLS_DIR / "build" / "chunks.jsonl"


def load_manifest(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = data.get("sources", [])
    ids = [s["id"] for s in sources]
    duplicates = [i for i, n in Counter(ids).items() if n > 1]
    if duplicates:
        raise SystemExit(f"duplicate source ids in manifest: {duplicates}")
    return sources


def extract_pages(pdf_path: Path, page_range: list[int] | None) -> list[Page]:
    reader = PdfReader(pdf_path)
    first, last = page_range or [1, len(reader.pages)]
    last = min(last, len(reader.pages))
    return [Page(n, reader.pages[n - 1].extract_text() or "") for n in range(first, last + 1)]


def build(source: dict[str, Any], sources_dir: Path, max_chars: int, overlap: int) -> list[Chunk]:
    pdf_path = sources_dir / source["file"]
    if not pdf_path.is_file():
        raise SystemExit(f"[{source['id']}] file not found: {pdf_path}")
    pages = extract_pages(pdf_path, source.get("pages"))
    return chunk_document(
        source_id=source["id"],
        source_title=source.get("title", source["id"]),
        short_name=source.get("short_name", source["id"]),
        language=source["language"],
        pages=pages,
        categories={str(k): v for k, v in (source.get("sections") or {}).items()},
        default_category=source.get("default_category", "general"),
        drop_patterns=source.get("drop_patterns", []),
        max_chars=max_chars,
        overlap_chars=overlap,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-chars", type=int, default=1200, help="maximum chunk size in characters")
    parser.add_argument("--overlap", type=int, default=200, help="characters repeated between chunks")
    parser.add_argument("--only", action="append", help="only build this source id (repeatable)")
    args = parser.parse_args()

    # pypdf logs a warning for every slightly malformed object in these PDFs; the text is fine.
    logging.getLogger("pypdf").setLevel(logging.ERROR)

    sources = [s for s in load_manifest(args.manifest) if s.get("use")]
    if args.only:
        sources = [s for s in sources if s["id"] in args.only]
    if not sources:
        print("no source selected", file=sys.stderr)
        return 1

    all_chunks: list[Chunk] = []
    for source in sources:
        chunks = build(source, args.manifest.parent / "sources", args.max_chars, args.overlap)
        sizes = [len(c.text) for c in chunks]
        print(
            f"{source['id']:<22} {len(chunks):>4} chunks  "
            f"median {int(statistics.median(sizes)) if sizes else 0:>4} chars  "
            f"max {max(sizes, default=0):>4}"
        )
        all_chunks.extend(chunks)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as fh:
        for chunk in all_chunks:
            fh.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")

    per_category = Counter(c.category for c in all_chunks)
    print(f"\n{len(all_chunks)} chunks -> {args.output.relative_to(ROOT)}")
    for category, count in sorted(per_category.items()):
        print(f"  {category:<20} {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
