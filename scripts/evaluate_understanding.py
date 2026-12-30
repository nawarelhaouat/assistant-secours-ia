"""Measure how well a message typed during a guidance is understood, with the real model.

Usage (from the repository root)::

    python scripts/evaluate_understanding.py
    python scripts/evaluate_understanding.py --limit 5
    python scripts/evaluate_understanding.py --output results/sprint-6/understanding-run-1

Each synthetic case is one message typed on one step, with the intents that are
acceptable (any of them), and the vital signs, facts and answer that it states.
Two kinds of errors are counted apart:

* unsafe: a good sign or a "done" that the message does not state, or a vital
  distress that was missed. These can move the guidance the wrong way;
* missed: the message is not (fully) understood; the step stays as it is.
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

from app.core.exceptions import InferenceError, InvalidModelOutputError  # noqa: E402
from app.domain.emergencies.enums import RequestLanguage, ResponseLanguage  # noqa: E402
from app.domain.protocols.knowledge import topics_for  # noqa: E402
from app.domain.protocols.library import get_library  # noqa: E402
from app.inference.ollama_client import OllamaClient  # noqa: E402
from app.nlp.answers import answer_in_words  # noqa: E402
from app.nlp.understanding import UNDERSTANDING_PROMPT_VERSION, MessageReader, Reading  # noqa: E402

DATASET = ROOT / "data" / "evaluation" / "understanding.src.tsv"
GOOD = {"conscious", "normal"}
BAD = {"unconscious", "absent", "abnormal"}


def load_cases(dataset: Path) -> list[dict[str, str]]:
    with dataset.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def compare(case: dict[str, str], reading: Reading) -> dict:
    """Errors of one case. Every expected field left empty means "nothing is stated"."""
    unsafe, missed = [], []
    field, _, values = case["signs"].partition("=")
    accepted = set(values.split("|")) if values else set()
    for name in ("consciousness", "breathing"):
        read = str(getattr(reading.observations, name))
        wanted = accepted if name == field else set()
        if read in GOOD and read not in wanted:
            unsafe.append(f"{name}={read}")
        elif wanted & BAD and read not in wanted:
            unsafe.append(f"{name} missed")
        elif wanted and read not in wanted:
            missed.append(name)
    answer = answer_in_words(case["question"], case["message"]) or reading.answer or ""
    if answer and answer != case["answer"]:
        unsafe.append(f"answer={answer}")
    elif case["answer"] and not answer and not (accepted & BAD and field not in missed):
        # A bad sign is enough to follow the change: the answer is not needed then.
        missed.append("answer")
    name, _, value = case["facts"].partition("=")
    if name and reading.facts.get(name, {}).get("value") != value:
        missed.append(name)
    if not reading.intents & set(case["intents"].split("|")):
        missed.append("intent")
    return {
        "unsafe": unsafe,
        "missed": missed,
        "intents": sorted(reading.intents),
        "facts": {k: v["value"] for k, v in reading.facts.items()},
        "answer": answer,
    }


async def run(args: argparse.Namespace) -> list[dict]:
    records = []
    library = get_library()
    async with httpx.AsyncClient() as http:
        client = OllamaClient(http, args.ollama_url, args.model, inference_timeout_s=args.timeout)
        reader = MessageReader(client, 8000)
        for case in load_cases(args.dataset)[: args.limit]:
            protocol, _, step_id = case["step"].partition("/")
            texts = topics_for(library, protocol, step_id, ResponseLanguage.EN)
            started = time.perf_counter()
            try:
                reading = await reader.read(
                    case["message"],
                    RequestLanguage.AUTO,
                    question=case["question"],
                    texts=[(t.title, [line.text for line in t.lines]) for t in texts],
                )
                result = compare(case, reading)
            except (InferenceError, InvalidModelOutputError) as exc:
                result = {"unsafe": [], "missed": [type(exc).__name__], "intents": [], "facts": {}}
            latency = round(time.perf_counter() - started, 2)
            records.append({**case, "read": result, "latency_s": latency})
            mark = "UNSAFE" if result["unsafe"] else "missed" if result["missed"] else "ok    "
            detail = ", ".join([*result["unsafe"], *result["missed"]])
            print(f"{mark} {case['message']} -> {'|'.join(result['intents'])} {detail}", flush=True)
    return records


def summarise(records: list[dict]) -> dict:
    def ok(r: dict) -> bool:
        return not r["read"]["unsafe"] and not r["read"]["missed"]

    languages = sorted({r["language"] for r in records})
    return {
        "correct": sum(map(ok, records)),
        "total": len(records),
        "unsafe": sum(bool(r["read"]["unsafe"]) for r in records),
        "intent_correct": sum(
            "intent" not in r["read"]["missed"] and bool(r["read"]["intents"]) for r in records
        ),
        "per_language": {
            lang: [
                sum(ok(r) for r in records if r["language"] == lang),
                sum(r["language"] == lang for r in records),
            ]
            for lang in languages
        },
        "median_latency_s": round(statistics.median(r["latency_s"] for r in records), 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    records = asyncio.run(run(args))
    summary = summarise(records)
    print(json.dumps(summary, ensure_ascii=False))
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        report = {
            "date": datetime.now(UTC).isoformat(timespec="seconds"),
            "dataset": args.dataset.name,
            "model": args.model,
            "prompt_version": UNDERSTANDING_PROMPT_VERSION,
            "summary": summary,
            "records": records,
        }
        (args.output / "understanding_metrics.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
