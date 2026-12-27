"""Measure how well typed answers are read, with the real model (no API needed, only Ollama).

Usage (from the repository root)::

    python scripts/evaluate_answers.py
    python scripts/evaluate_answers.py --limit 5
    python scripts/evaluate_answers.py --llm-only
    python scripts/evaluate_answers.py --output results/sprint-5/answers-run-2

Each synthetic case is one question, one message and the answer that the message states
("not_said" when it states none). A wrong answer is worse than a missed one: the first
changes the guidance, the second only makes the assistant ask again.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api")]

from app.inference.ollama_client import OllamaClient  # noqa: E402
from app.nlp.answers import ANSWERS_PROMPT_VERSION, NOT_SAID, AnswerReader  # noqa: E402

DATASET = ROOT / "data" / "evaluation" / "answers.src.tsv"


def load_cases(dataset: Path) -> list[dict[str, str]]:
    with dataset.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def summarise(records: list[dict]) -> dict:
    wrong = [r for r in records if r["read"] not in {r["expected"], NOT_SAID}]
    missed = [r for r in records if r["read"] == NOT_SAID != r["expected"]]
    languages = sorted({r["language"] for r in records})
    return {
        "correct": sum(r["read"] == r["expected"] for r in records),
        "total": len(records),
        "wrong": wrong,
        "missed": missed,
        "per_language": {
            lang: [
                sum(r["read"] == r["expected"] for r in records if r["language"] == lang),
                sum(r["language"] == lang for r in records),
            ]
            for lang in languages
        },
        "median_latency_s": round(statistics.median(r["latency_s"] for r in records), 1),
    }


async def run(args: argparse.Namespace) -> list[dict]:
    records = []
    async with httpx.AsyncClient() as http:
        reader = AnswerReader(OllamaClient(http, args.ollama_url, args.model))
        for case in load_cases(args.dataset)[: args.limit]:
            started = time.perf_counter()
            question, message, earlier = case["question"], case["message"], case["earlier"]
            if args.llm_only:
                read = (await reader.read([question], message, earlier)).get(question)
            else:
                read = await reader.answer(question, message, earlier)
            read = read or NOT_SAID
            latency = round(time.perf_counter() - started, 2)
            records.append({**case, "read": read, "latency_s": latency})
            mark = "ok " if read == case["expected"] else "BAD"
            print(f"{mark} {case['question']}: {case['message']} -> {read}", flush=True)
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--llm-only", action="store_true", help="skip the keywords, to measure the LLM alone")
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    records = asyncio.run(run(args))
    summary = summarise(records)
    print(json.dumps({k: v for k, v in summary.items() if k not in {"wrong", "missed"}}, ensure_ascii=False))
    print(f"wrong: {len(summary['wrong'])}, missed: {len(summary['missed'])}")
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        report = {
            "date": datetime.now(UTC).isoformat(timespec="seconds"),
            "dataset": args.dataset.name,
            "model": args.model,
            "prompt_version": ANSWERS_PROMPT_VERSION,
            "summary": summary,
            "records": records,
        }
        (args.output / "answers_metrics.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
