"""Measure how questions typed during a guidance are answered, with the real model.

Usage (from the repository root)::

    python scripts/evaluate_replies.py                     # validated wording only
    python scripts/evaluate_replies.py --reword fr,en,ar   # also ask for a rewording
    python scripts/evaluate_replies.py --provider env      # model configured in .env
    python scripts/evaluate_replies.py --output results/sprint-6/replies-run-1

Each synthetic case is one question typed on one step, with the validated texts that
answer it (French titles; NONE: no text does). What is counted:

* right / wrong text, and "silent": no text found although one answers;
* with ``--reword``: how many rewordings passed the checks, and why the others did not.

Every accepted rewording is printed next to its source: it must be read by a person
before its language is added to GROQ_REPLY_LANGUAGES or OLLAMA_REPLY_LANGUAGES.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api")]

from app.application import _inference_client  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.exceptions import InferenceError, InvalidModelOutputError  # noqa: E402
from app.domain.emergencies.enums import RequestLanguage, ResponseLanguage  # noqa: E402
from app.domain.protocols.knowledge import answer_lines, topics_for  # noqa: E402
from app.domain.protocols.library import get_library  # noqa: E402
from app.inference.ollama_client import OllamaClient  # noqa: E402
from app.nlp.responder import REPLY_PROMPT_VERSION, ReplyWriter  # noqa: E402
from app.nlp.topics import choose_topic, lines_for  # noqa: E402
from app.nlp.understanding import UNDERSTANDING_PROMPT_VERSION, MessageReader  # noqa: E402

DATASET = ROOT / "data" / "evaluation" / "replies.src.tsv"


class Refusals(logging.Handler):
    """Remembers why the last rewording was refused."""

    reason = ""

    def emit(self, record: logging.LogRecord) -> None:
        if record.msg in {"reply_refused", "reply_failed"}:
            self.reason = str(getattr(record, "reason", record.msg))


def load_cases(dataset: Path) -> list[dict[str, str]]:
    with dataset.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def verdict(case: dict[str, str], title: str | None) -> str:
    accepted = case["texts"].split("|")
    if title is None:
        return "right" if "NONE" in accepted else "silent"
    return "right" if any(a != "NONE" and title.startswith(a) for a in accepted) else "wrong"


async def run(args: argparse.Namespace) -> list[dict]:
    library, records, refusals = get_library(), [], Refusals()
    writer_log = logging.getLogger("app.nlp.responder")
    writer_log.addHandler(refusals)
    writer_log.setLevel(logging.INFO)
    writer_log.propagate = False
    async with httpx.AsyncClient() as http:
        if args.provider == "env":
            client = _inference_client(Settings(), http)
        else:
            client = OllamaClient(http, args.ollama_url, args.model, inference_timeout_s=args.timeout)
        reader = MessageReader(client, 8000)
        writer = ReplyWriter(client, 8000, [ResponseLanguage(x) for x in args.reword.split(",") if x])
        for case in load_cases(args.dataset)[: args.limit]:
            step, lang = case["step"].split("/"), ResponseLanguage(case["language"])
            english, topics, french = (
                topics_for(library, *step, x) for x in (ResponseLanguage.EN, lang, ResponseLanguage.FR)
            )
            question = library.step(*step).question or "done"
            started = time.perf_counter()
            try:
                reading = await reader.read(
                    case["message"],
                    RequestLanguage.AUTO,
                    question=question,
                    texts=[(t.title, [line.text for line in t.lines]) for t in english],
                )
            except (InferenceError, InvalidModelOutputError) as exc:
                records.append({**case, "verdict": "error", "error": type(exc).__name__})
                print(f"error  {case['message']} {exc}", flush=True)
                continue
            intents = [i.value for i in reading.intents]
            index, picked = choose_topic(case["message"], topics, reading.topic, reading.lines, intents)
            lines, written, reason = (), None, ""
            if index is not None:
                lines = lines_for(case["message"], topics[index], french[index], picked, intents, None)
                if writer.writes(lang):
                    refusals.reason = ""
                    whole = answer_lines(topics[index], (), None)
                    written = await writer.write(case["message"], whole, lang)
                    reason = refusals.reason
                    if written is not None and not written.sentences:
                        reason = "not_covered"
            title = french[index].title if index is not None and lines else None
            record = {
                **case,
                "verdict": verdict(case, title),
                "by_llm": reading.topic,
                "intents": intents,
                "text": title,
                "lines": [line.text for line in lines],
                "reworded": list(written.sentences) if written else [],
                "refused": reason,
                "latency_s": round(time.perf_counter() - started, 1),
            }
            records.append(record)
            print(f"{record['verdict']:6} {case['message']} -> {title} {intents} {reason}", flush=True)
            for text in record["reworded"] or record["lines"][:2]:
                print(f"         {'~' if record['reworded'] else '='} {text}", flush=True)
    return records


def summarise(records: list[dict]) -> dict:
    asked = [r for r in records if r.get("reworded") or r.get("refused")]
    return {
        "total": len(records),
        "verdicts": dict(Counter(r["verdict"] for r in records)),
        "rewordings_accepted": sum(bool(r["reworded"]) for r in asked),
        "rewordings_refused": dict(Counter(r["refused"] for r in asked if r["refused"])),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--provider", choices=["ollama", "env"], default="ollama")
    parser.add_argument("--ollama-url", default="http://localhost:11435")
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--reword", default="", help="languages to reword, such as fr,en")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--output", type=Path, default=None, help="directory for the records")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    records = asyncio.run(run(args))
    summary = summarise(records) | {
        "understanding_prompt": UNDERSTANDING_PROMPT_VERSION,
        "reply_prompt": REPLY_PROMPT_VERSION,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        with (args.output / "records.jsonl").open("w", encoding="utf-8") as file:
            file.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    main()
