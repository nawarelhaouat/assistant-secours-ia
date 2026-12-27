"""Regenerate the JSON datasets from the human-editable ``*.src.tsv`` files.

* cases.src.tsv     -> classification_cases.json     (Sprint 1: French, Arabic, Darija)
* cases_en.src.tsv  -> classification_cases_en.json  (Sprint 5: English)
* guidance.src.tsv  -> guidance_cases.json           (Sprint 5: guided mode, 4 languages)
"""

import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
DISCLAIMER = (
    "Synthetic, simulated messages. Labels are initial engineering annotations, "
    "not medically validated ground truth."
)


def _obs(spec: str) -> dict:
    out: dict = {}
    for part in filter(None, spec.split(";")):
        key, values = part.split("=")
        out[key] = [int(v) if v.isdigit() else v for v in values.split("|")]
    return out


def _rows(source: str) -> list[dict[str, str]]:
    with (HERE / source).open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate case ids in {source}")
    return rows


def _write(target: str, name: str, conventions: dict[str, str], cases: list[dict]) -> None:
    dataset = {
        "name": name,
        "version": "1.0.0",
        "disclaimer": DISCLAIMER,
        "label_conventions": conventions,
        "cases": cases,
    }
    (HERE / target).write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{target}: {len(cases)} cases written")


def build_classification(source: str, target: str, name: str) -> None:
    cases = [
        {
            "id": r["id"],
            "message": r["message"],
            "scenario": r["scenario"],
            "tags": r["tags"].split(","),
            "accepted_languages": r["langs"].split("|"),
            "accepted_types": r["types"].split("|"),
            "expected_observations": _obs(r["obs"]),
            "expect_clarification": {"true": True, "false": False, "null": None}[r["clar"]],
        }
        for r in _rows(source)
    ]
    conventions = {
        "accepted_types": "Any listed category is correct; the first one is the reference label.",
        "expected_observations": "Only listed fields are scored; each lists the acceptable values.",
        "expect_clarification": "true/false when an expectation exists, null when not scored.",
    }
    _write(target, name, conventions, cases)


def build_guidance(source: str, target: str) -> None:
    cases = [
        {
            "id": r["id"],
            "message": r["message"],
            "scenario": r["scenario"],
            "tags": r["tags"].split(","),
            "facts": {k: v[0] for k, v in _obs(r["facts"]).items()},
            "details": r["details"] or None,
            "expected": r["expected"],
        }
        for r in _rows(source)
    ]
    conventions = {
        "facts": "True state of the simulated person: used to answer the questions of the assistant.",
        "details": "Reply to the open question, null when the simulated user has nothing to add.",
        "expected": "Protocol that must be reached, or 'stopped' when no protocol must start.",
    }
    _write(target, "sprint-5-synthetic-guidance", conventions, cases)


def main() -> None:
    build_classification("cases.src.tsv", "classification_cases.json", "sprint-1-synthetic-classification")
    build_classification(
        "cases_en.src.tsv", "classification_cases_en.json", "sprint-5-synthetic-classification-en"
    )
    build_guidance("guidance.src.tsv", "guidance_cases.json")


if __name__ == "__main__":
    main()
