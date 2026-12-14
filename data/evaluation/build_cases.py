"""Regenerate classification_cases.json from the human-editable cases.src.tsv."""

import csv
import json
from pathlib import Path

HERE = Path(__file__).parent


def _obs(spec: str) -> dict:
    out: dict = {}
    for part in filter(None, spec.split(";")):
        key, values = part.split("=")
        out[key] = [int(v) if v.isdigit() else v for v in values.split("|")]
    return out


def main() -> None:
    with (HERE / "cases.src.tsv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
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
        for r in rows
    ]
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case ids")
    dataset = {
        "name": "sprint-1-synthetic-classification",
        "version": "1.0.0",
        "disclaimer": (
            "Synthetic, simulated messages. Labels are initial engineering annotations, "
            "not medically validated ground truth."
        ),
        "label_conventions": {
            "accepted_types": "Any listed category is correct; the first one is the reference label.",
            "expected_observations": "Only listed fields are scored; each lists the acceptable values.",
            "expect_clarification": "true/false when an expectation exists, null when not scored.",
        },
        "cases": cases,
    }
    (HERE / "classification_cases.json").write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{len(cases)} cases written")


if __name__ == "__main__":
    main()
