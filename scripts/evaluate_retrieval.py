"""Evaluate protocol retrieval on the Sprint 1 synthetic cases.

For every case whose expected category is a supported emergency, the raw user
message is sent to the retriever in two modes:

* ``raw``      : no filter, pure semantic search over the whole corpus.
                 Metric: does the top hit (hit@1) / any of the top 5 (hit@5)
                 belong to the expected category?
* ``filtered`` : search restricted to the expected category (as if the Sprint 1
                 classifier were right). Metric: is the selected fiche the main
                 PSC procedure of that category (main_fiche@1)?

The filtered mode uses the reference category on purpose, to measure retrieval
alone; the end-to-end quality is bounded by the classifier accuracy (Sprint 1).

Usage::

    python scripts/evaluate_retrieval.py --ollama-url http://localhost:11435
    python scripts/evaluate_retrieval.py --output results/sprint-2/retrieval-run-1
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.domain.emergencies.enums import SUPPORTED_EMERGENCIES  # noqa: E402
from app.retrieval.embeddings import OllamaEmbedder  # noqa: E402
from app.retrieval.qdrant_client import QdrantConnector  # noqa: E402
from app.retrieval.retriever import ProtocolRetriever  # noqa: E402

CASES = ROOT / "data" / "evaluation" / "classification_cases.json"
SUPPORTED = {e.value for e in SUPPORTED_EMERGENCIES}
# Main citizen-level procedure (PSC) expected for each category.
MAIN_FICHE = {
    "external_bleeding": "02PR01",
    "choking": "02PR02",
    "cardiac_arrest": "02PR03",
    "unconsciousness": "02PR04",
    "suspected_stroke": "02PR05",
    "burn": "02PR07",
}


def pct(hits: int, total: int) -> str:
    return f"{100 * hits / total:.1f} %" if total else "n/a"


async def evaluate(args: argparse.Namespace) -> list[dict]:
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    cases = [c for c in cases if c["accepted_types"][0] in SUPPORTED]
    rows: list[dict] = []
    async with httpx.AsyncClient() as http:
        retriever = ProtocolRetriever(
            OllamaEmbedder(http, args.ollama_url, args.model),
            QdrantConnector(http, args.qdrant_url),
            args.collection,
            top_k=5,
        )
        for i, case in enumerate(cases, 1):
            expected = case["accepted_types"][0]
            raw = await retriever.retrieve(case["message"], None)
            filtered = await retriever.retrieve(case["message"], expected)
            raw_categories = [p.category for p in raw.passages]
            fiche = filtered.fiche
            rows.append(
                {
                    "id": case["id"],
                    "language": case["tags"][0],
                    "expected": expected,
                    "raw_top_category": raw_categories[0] if raw_categories else "",
                    "raw_top_score": round(raw.passages[0].score, 3) if raw.passages else "",
                    "raw_hit1": bool(raw_categories) and raw_categories[0] == expected,
                    "raw_hit5": expected in raw_categories,
                    "filtered_fiche": f"{fiche.section_code} {fiche.section_title}" if fiche else "",
                    "filtered_main_fiche1": bool(fiche) and fiche.section_code == MAIN_FICHE[expected],
                    "message": case["message"],
                }
            )
            print(
                f"  {i:>2}/{len(cases)} {case['id']:<14} raw={rows[-1]['raw_top_category']:<18} "
                f"fiche={rows[-1]['filtered_fiche']}"
            )
    return rows


def report(rows: list[dict], args: argparse.Namespace) -> str:
    lines = [
        "# Évaluation du retrieval - Sprint 2",
        "",
        f"- Date : {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"- Modèle d'embedding : `{args.model}` | Collection : `{args.collection}`",
        f"- Cas : {len(rows)} (catégories supportées du jeu Sprint 1, messages bruts)",
        "",
        "> Données synthétiques. Le mode filtré utilise la catégorie de référence pour mesurer le"
        " retrieval seul.",
        "",
        "| Groupe | n | raw hit@1 | raw hit@5 | filtré : fiche principale@1 |",
        "|---|---|---|---|---|",
    ]
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[f"langue = {row['language']}"].append(row)
        groups[f"catégorie = {row['expected']}"].append(row)
    for name, group in [("**tous**", rows), *sorted(groups.items())]:
        n = len(group)
        lines.append(
            f"| {name} | {n} | {pct(sum(r['raw_hit1'] for r in group), n)} "
            f"| {pct(sum(r['raw_hit5'] for r in group), n)} "
            f"| {pct(sum(r['filtered_main_fiche1'] for r in group), n)} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--qdrant-url", default=os.getenv("QDRANT_URL", "http://localhost:6333"))
    parser.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION", "protocols"))
    parser.add_argument("--model", default=os.getenv("EMBEDDING_MODEL", "bge-m3"))
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "sprint-2" / "retrieval-run-1")
    args = parser.parse_args()

    rows = asyncio.run(evaluate(args))
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "retrieval_predictions.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    text = report(rows, args)
    (args.output / "retrieval_report.md").write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
