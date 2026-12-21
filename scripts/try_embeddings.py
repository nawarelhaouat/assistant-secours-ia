"""Discover BGE-M3 embeddings: which sentences are "close" in vector space?

Embeds a few emergency descriptions (French, darija, English) and a few protocol
sentences, then prints the cosine similarity matrix. Sentences about the same
situation should score high even across languages; that is what makes semantic
search work.

Usage (Ollama running, ``ollama pull bge-m3`` done)::

    python scripts/try_embeddings.py
    python scripts/try_embeddings.py --base-url http://localhost:11435   # Ollama in Docker (dev override)
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.retrieval.embeddings import OllamaEmbedder, cosine_similarity  # noqa: E402

QUESTIONS = {
    "Q1 fr": "Mon père est tombé, il ne répond plus et ne respire pas",
    "Q2 darija": "bba tah, ma kayjawebch w ma kayt9ennefch",
    "Q3 en": "A child is choking on food and cannot cough",
    "Q4 fr": "Je me suis brûlé la main avec de l'eau bouillante",
}
PASSAGES = {
    "P1 arrêt": "Arrêt cardiaque : la victime ne répond pas et ne respire pas. Commencer la RCP.",
    "P2 obstr.": "Obstruction des voies aériennes : donner 5 claques dans le dos.",
    "P3 brûlure": "Brûlure : refroidir la zone brûlée avec de l'eau tempérée pendant 20 minutes.",
    "P4 hémor.": "Hémorragie : comprimer immédiatement l'endroit qui saigne.",
}


async def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base-url", default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--model", default=os.getenv("EMBEDDING_MODEL", "bge-m3"))
    args = parser.parse_args()

    async with httpx.AsyncClient() as http:
        embedder = OllamaEmbedder(http, args.base_url, args.model)
        q_vectors = await embedder.embed(list(QUESTIONS.values()))
        p_vectors = await embedder.embed(list(PASSAGES.values()))

    print(f"model {args.model}: {len(q_vectors[0])} dimensions\n")
    print(" " * 12 + "".join(f"{name:>13}" for name in PASSAGES))
    for q_name, q_vec in zip(QUESTIONS, q_vectors, strict=True):
        scores = [cosine_similarity(q_vec, p_vec) for p_vec in p_vectors]
        best = max(range(len(scores)), key=scores.__getitem__)
        cells = "".join(f"{s:>12.3f}{'*' if i == best else ' '}" for i, s in enumerate(scores))
        print(f"{q_name:<12}{cells}")
    print("\n* = closest passage. Expected: Q1/Q2 -> P1, Q3 -> P2, Q4 -> P3.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
