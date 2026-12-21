"""Ask the indexed protocols a question and print the closest chunks.

Usage::

    python scripts/search_protocols.py "il ne respire plus" --ollama-url http://localhost:11435
    python scripts/search_protocols.py "il ne respire plus" --category cardiac_arrest
    python scripts/search_protocols.py "brûlure eau bouillante" --category burn --limit 3

``--category`` keeps only chunks of that emergency category plus the "general"
ones, which is how the API will use the Sprint 1 classification.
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


async def run(args: argparse.Namespace) -> int:
    async with httpx.AsyncClient() as http:
        embedder = OllamaEmbedder(http, args.ollama_url, args.model)
        qdrant = QdrantConnector(http, args.qdrant_url)
        vector = await embedder.embed_one(args.question)
        filters = {"category": [args.category, "general"]} if args.category else None
        hits = await qdrant.search(args.collection, vector, limit=args.limit, filters=filters)

    print(
        f'Question: "{args.question}"' + (f"  [category: {args.category} + general]" if args.category else "")
    )
    for rank, hit in enumerate(hits, 1):
        p = hit.payload
        pages = f"p.{p['page_start']}" + (f"-{p['page_end']}" if p["page_end"] != p["page_start"] else "")
        print(f"\n#{rank}  score {hit.score:.3f}  {p['source_id']} {pages}  [{p['category']}]")
        print(textwrap.indent(textwrap.shorten(p["text"], width=args.width, placeholder=" ..."), "    "))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("question")
    parser.add_argument("--category", help="emergency category, e.g. cardiac_arrest, choking, burn")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--width", type=int, default=300, help="characters of each chunk to print")
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--qdrant-url", default=os.getenv("QDRANT_URL", "http://localhost:6333"))
    parser.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION", "protocols"))
    parser.add_argument("--model", default=os.getenv("EMBEDDING_MODEL", "bge-m3"))
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
