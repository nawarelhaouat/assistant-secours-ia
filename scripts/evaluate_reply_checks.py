"""Measure whether the checks on reworded replies catch a changed meaning. No model needed.

Usage (from the repository root)::

    python scripts/evaluate_reply_checks.py
    python scripts/evaluate_reply_checks.py --output results/sprint-6/reply-checks/after.json

Each case is a reply to a validated text: either faithful, or wrong in one way (order,
position, age, negation, limit, condition, manner, stop, addition, omission). "team": written
by hand together with the checks, so a good score is expected. "model": written by qwen2.5:7b
once the checks were finished, then sorted by hand. A wrong reply that passes would be shown
to the user; a faithful reply that is refused only loses its wording: the validated text is
shown instead.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api")]

from app.domain.emergencies.enums import ResponseLanguage  # noqa: E402
from app.domain.protocols.knowledge import Line, topics_for  # noqa: E402
from app.domain.protocols.library import get_library  # noqa: E402
from app.guardrails.reply_validation import reply_error  # noqa: E402

DATASET = ROOT / "data" / "evaluation" / "reply_meaning.src.tsv"


def load_cases() -> list[dict[str, str]]:
    with DATASET.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def source_lines(case: dict[str, str]) -> list[Line]:
    protocol, step, index = case["step"].split("/")
    lines = topics_for(get_library(), protocol, step, ResponseLanguage(case["language"]))[int(index)].lines
    cited = [lines[int(i) - 1] for i in case["lines"].split(",") if i] or list(lines)
    # As in the application: a known age leaves out the lines about the others.
    return [x for x in cited if not case["age"] or not x.ages or case["age"] in x.ages]


def check(case: dict[str, str]) -> str | None:
    """Why the reply is refused, or ``None`` when it would be shown."""
    return reply_error(
        case["reply"].split(" | "),
        source_lines(case),
        ResponseLanguage(case["language"]),
        age=case["age"] or None,
    )


def summarise(cases: list[dict[str, str]]) -> dict:
    wrong = [c for c in cases if c["expected"] == "refuse"]
    faithful = [c for c in cases if c["expected"] == "keep"]
    missed = Counter(c["kind"] for c in wrong if check(c) is None)
    return {
        "wrong_refused": f"{len(wrong) - missed.total()}/{len(wrong)}",
        "wrong_shown_by_kind": dict(missed),
        "faithful_kept": f"{sum(check(c) is None for c in faithful)}/{len(faithful)}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=None, help="JSON file for the summary")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    cases, summary = load_cases(), {}
    for author in ("team", "model"):
        chosen = [c for c in cases if c["author"] == author]
        summary[author] = summarise(chosen)
        for case in chosen:
            reason = check(case)
            if (reason is None) != (case["expected"] == "keep"):
                label = "SHOWN  " if reason is None else "REFUSED"
                print(f"{label} {case['kind'] or 'faithful':9} {reason or '':15} {case['reply']}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
