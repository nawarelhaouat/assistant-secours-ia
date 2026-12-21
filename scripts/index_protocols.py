"""Step 2 of the RAG ingestion: chunks -> BGE-M3 vectors -> Qdrant collection.

Reads ``data/protocols/build/chunks.jsonl`` (made by ``scripts/build_chunks.py``),
embeds every chunk with the configured Ollama embedding model and upserts the
vectors, with the chunk metadata as payload, into the Qdrant collection.

Chunk ids are deterministic, so running the script twice does not create
duplicates. Use ``--recreate`` after changing the chunking or the model, to drop
vectors that no longer exist.

Usage (dev override running: Ollama on 11435, Qdrant on 6333)::

    python scripts/index_protocols.py --ollama-url http://localhost:11435 --recreate
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.retrieval.embeddings import OllamaEmbedder  # noqa: E402
from app.retrieval.qdrant_client import Point, QdrantConnector  # noqa: E402

DEFAULT_CHUNKS = ROOT / "data" / "protocols" / "build" / "chunks.jsonl"
# Payload fields used in search filters get an index.
INDEXED_FIELDS = ("category", "language", "source_id", "section_code", "section_title", "fiche_type")


def load_chunks(path: Path) -> list[dict]:
    if not path.is_file():
        raise SystemExit(f"{path} not found: run scripts/build_chunks.py first")
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


async def run(args: argparse.Namespace) -> int:
    chunks = load_chunks(args.chunks)
    print(f"{len(chunks)} chunks from {args.chunks.relative_to(ROOT)}")

    async with httpx.AsyncClient() as http:
        embedder = OllamaEmbedder(
            http, args.ollama_url, args.model, dimension=args.dimension, batch_size=args.batch_size
        )
        qdrant = QdrantConnector(http, args.qdrant_url)

        exists = await qdrant.collection_exists(args.collection)
        if args.recreate or not exists:
            await qdrant.create_collection(args.collection, args.dimension, recreate=args.recreate)
            for field in INDEXED_FIELDS:
                await qdrant.create_keyword_index(args.collection, field)
            print(f"collection '{args.collection}' created ({args.dimension} dims, cosine)")

        started = time.perf_counter()
        for start in range(0, len(chunks), args.batch_size):
            batch = chunks[start : start + args.batch_size]
            vectors = await embedder.embed([c["text"] for c in batch])
            points = [
                Point(id=c["chunk_id"], vector=v, payload={**c, "embedding_model": args.model})
                for c, v in zip(batch, vectors, strict=True)
            ]
            await qdrant.upsert(args.collection, points)
            done = start + len(batch)
            rate = done / (time.perf_counter() - started)
            print(f"  {done:>4}/{len(chunks)}  ({rate:.1f} chunks/s)", end="\r", flush=True)

        total = await qdrant.count(args.collection)
        print(f"\n[OK] {total} points in '{args.collection}' ({time.perf_counter() - started:.0f}s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--qdrant-url", default=os.getenv("QDRANT_URL", "http://localhost:6333"))
    parser.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION", "protocols"))
    parser.add_argument("--model", default=os.getenv("EMBEDDING_MODEL", "bge-m3"))
    parser.add_argument("--dimension", type=int, default=int(os.getenv("EMBEDDING_DIMENSION", "1024")))
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--recreate", action="store_true", help="drop and rebuild the collection")
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
