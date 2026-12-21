"""Ask the indexed protocols a question and print what the retriever returns.

Usage::

    python scripts/search_protocols.py "il saigne beaucoup du bras" --ollama-url http://localhost:11435
    python scripts/search_protocols.py "il saigne beaucoup du bras" --category external_bleeding
    python scripts/search_protocols.py "il saigne beaucoup du bras" --category external_bleeding --fiche

``--category`` restricts the search to one emergency category (what the API does
with the Sprint 1 classification). ``--fiche`` prints the complete fiche rebuilt
from the best hit instead of the passages.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import textwrap
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.retrieval.embeddings import OllamaEmbedder  # noqa: E402
from app.retrieval.qdrant_client import QdrantConnector  # noqa: E402
from app.retrieval.retriever import ProtocolRetriever  # noqa: E402


def pages(start: int, end: int) -> str:
    return f"p.{start}" + (f"-{end}" if end != start else "")


async def run(args: argparse.Namespace) -> int:
    async with httpx.AsyncClient() as http:
        retriever = ProtocolRetriever(
            OllamaEmbedder(http, args.ollama_url, args.model),
            QdrantConnector(http, args.qdrant_url),
            args.collection,
            top_k=args.limit,
        )
        result = await retriever.retrieve(args.question, args.category)

    scope = f"  [category: {args.category}]" if args.category else "  [no filter]"
    print(f'Question: "{args.question}"{scope}')
    if args.fiche:
        fiche = result.fiche
        if fiche is None:
            print("\nno fiche (no hit, or best hit comes from a document without fiches)")
            return 0
        print(
            f"\nFiche {fiche.section_code} '{fiche.section_title}' - {fiche.source_title} "
            f"{pages(fiche.page_start, fiche.page_end)} (score {fiche.score:.3f})\n"
        )
        print(fiche.text)
        return 0
    for rank, p in enumerate(result.passages, 1):
        print(
            f"\n#{rank}  score {p.score:.3f}  {p.source_id} {pages(p.page_start, p.page_end)}  [{p.category}]"
        )
        print(textwrap.indent(textwrap.shorten(p.text, width=args.width, placeholder=" ..."), "    "))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("question")
    parser.add_argument("--category", help="emergency category, e.g. cardiac_arrest, choking, burn")
    parser.add_argument("--fiche", action="store_true", help="print the complete fiche of the best hit")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--width", type=int, default=300, help="characters of each passage to print")
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--qdrant-url", default=os.getenv("QDRANT_URL", "http://localhost:6333"))
    parser.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION", "protocols"))
    parser.add_argument("--model", default=os.getenv("EMBEDDING_MODEL", "bge-m3"))
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
