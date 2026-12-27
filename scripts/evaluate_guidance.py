"""Play the synthetic scenarios of the guided mode against the live API.

Usage:
    python scripts/evaluate_guidance.py                      # API at http://127.0.0.1:8000
    python scripts/evaluate_guidance.py --limit 3            # quick smoke run
    python scripts/evaluate_guidance.py --output results/sprint-5/guidance-run-2

Each scenario has a first message and the true state of the person. A simulated
user sends the message, then answers the predefined questions from that state
until no question about consciousness, breathing or bleeding is left. The
protocol on screen at that moment is compared with the expected one.

Only real answers of the running system are scored. If the API is not ready,
the script stops. The simulated user always answers correctly and never panics:
the results are therefore an upper bound of what real users would get.

What is measured (also written into guidance_report.md):
* Success: the expected protocol is reached ('stopped' when none must start).
* Missed vital emergency: a person in cardiac arrest who is not led to the
  cardiac arrest protocol. This is the most serious error of the prototype.
* First label: category given by the first answer, before any question.
* Technical failures (502/503) always count as errors.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "evaluation" / "guidance_cases.json"
LANGUAGES = ("fr", "en", "ar", "darija")
VITAL = "cardiac_arrest"
MAX_TURNS = 12

# The only step question about the state of the person; the others depend on the gesture.
_STEP_FIELDS = {"unconsciousness/check_breathing": "breathing"}
_ANSWERS = {
    "conscious": "yes",
    "unconscious": "no",
    "normal": "yes",
    "abnormal": "no",
    "absent": "no",
    "present": "yes",
}


def next_input(case: dict[str, Any], body: dict[str, Any]) -> dict[str, Any] | None:
    """What the simulated user sends next; None when the scenario is over."""
    prompt = body["prompt"]
    if prompt is None:
        return None
    kind, _, name = prompt["id"].partition(":")
    if kind == "clarification" and not prompt["choices"]:
        return {"message": case["details"]} if case["details"] else None
    if kind in {"clarification", "recheck"}:
        field = name.partition(":")[0]
    else:
        field = _STEP_FIELDS.get(body["step"]["id"]) if body["step"] else None
        if field is None:
            return None
    value = case["facts"][field]
    # "no bleeding" and "not breathing" are both "absent" and both answered by "no".
    return {"answer": {"prompt_id": prompt["id"], "choice": _ANSWERS.get(value, "unknown")}}


def outcome(body: dict[str, Any]) -> str:
    if body["notice"] == "stopped_failure":
        return "technical_failure"
    if body["phase"] == "guidance":
        return body["emergency_type"]
    return "stopped" if body["phase"] == "stopped" else "unfinished"


def play(client: httpx.Client, api_url: str, case: dict[str, Any], pause: float = 0.0) -> dict[str, Any]:
    payload: dict[str, Any] | None = {"message": case["message"]}
    session, questions, messages, latencies, first, body = None, 0, 0, [], None, {}
    for _ in range(MAX_TURNS):
        if "message" in payload:
            if pause:
                time.sleep(pause)
            messages += 1
        else:
            questions += 1
        started = time.perf_counter()
        response = client.post(f"{api_url}/api/guide", json={"session_id": session, **payload})
        elapsed = time.perf_counter() - started
        body = response.json()
        if "phase" not in body:  # never invent an answer
            raise RuntimeError(f"case {case['id']} rejected by the API: {body}")
        if "message" in payload:
            latencies.append(elapsed)
        session = body["session_id"]
        first = first or body["emergency_type"]
        payload = next_input(case, body)
        if payload is None:
            break
    return {
        "id": case["id"],
        "reached": outcome(body),
        "first_label": first,
        "questions": questions,
        "messages": messages,
        "latency_s": latencies[0],
        "observations": body["observations"],
    }


def compute_metrics(cases: list[dict[str, Any]], records: list[dict[str, Any]]) -> dict[str, Any]:
    pairs = list(zip(cases, records, strict=True))

    def score(selected: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, int]:
        return {"ok": sum(r["reached"] == c["expected"] for c, r in selected), "n": len(selected)}

    vital = [(c, r) for c, r in pairs if c["expected"] == VITAL]
    latencies = [r["latency_s"] for r in records]
    guided = [r["questions"] for c, r in pairs if c["expected"] != "stopped"]
    expected = sorted({c["expected"] for c in cases})
    return {
        "overall": score(pairs),
        "first_label": {
            "ok": sum(r["first_label"] == c["expected"] for c, r in pairs if c["expected"] != "stopped"),
            "n": len(guided),
        },
        "per_language": {
            lang: score(found) for lang in LANGUAGES if (found := [p for p in pairs if lang in p[0]["tags"]])
        },
        "per_expected": {e: score([p for p in pairs if p[0]["expected"] == e]) for e in expected},
        "vital": score(vital),
        "missed_vital": [c["id"] for c, r in vital if r["reached"] != VITAL],
        "errors": [
            {"id": c["id"], "expected": c["expected"], "reached": r["reached"]}
            for c, r in pairs
            if r["reached"] != c["expected"]
        ],
        "technical_failures": sum(r["reached"] == "technical_failure" for r in records),
        "questions": {
            "mean": statistics.fmean(guided) if guided else None,
            "distribution": dict(sorted(Counter(guided).items())),
        },
        "latency_s": {
            "median": statistics.median(latencies) if latencies else None,
            "max": max(latencies) if latencies else None,
        },
    }


def _score(s: dict[str, int]) -> str:
    return f"{s['ok']} / {s['n']} ({100 * s['ok'] / s['n']:.0f} %)" if s["n"] else "n/a"


def render_report(m: dict[str, Any], meta: dict[str, Any]) -> str:
    lines = [
        "# Évaluation du guidage étape par étape",
        "",
        f"- Date d'exécution : {meta['executed_at']}",
        f"- Modèle : `{meta['model']}`",
        f"- Jeu de données : `{meta['dataset']}` v{meta['dataset_version']}, {m['overall']['n']} scénarios",
        "",
        "> Scénarios synthétiques, annotés par l'équipe et non validés médicalement. L'utilisateur simulé "
        "répond toujours juste aux questions : de vraies personnes obtiendraient au mieux ces résultats.",
        "",
        "## Résultats",
        "",
        "| Mesure | Valeur |",
        "|---|---|",
        f"| Bon protocole atteint | {_score(m['overall'])} |",
        f"| Bonne catégorie dès la première réponse, avant toute question | {_score(m['first_label'])} |",
        f"| Arrêts cardiaques menés au bon protocole | {_score(m['vital'])} |",
        f"| Défaillances techniques | {m['technical_failures']} |",
        f"| Questions posées par scénario, en moyenne | {m['questions']['mean']:.1f} |",
        f"| Première réponse : durée médiane / maximale | {m['latency_s']['median']:.1f} s / "
        f"{m['latency_s']['max']:.1f} s |",
        "",
        "## Par langue du message",
        "",
        "| Langue | Bon protocole |",
        "|---|---|",
        *(f"| {lang} | {_score(s)} |" for lang, s in m["per_language"].items()),
        "",
        "## Par protocole attendu",
        "",
        "| Attendu | Atteint |",
        "|---|---|",
        *(f"| {name} | {_score(s)} |" for name, s in m["per_expected"].items()),
        "",
        "## Erreurs",
        "",
    ]
    if m["errors"]:
        lines += ["| Scénario | Attendu | Atteint |", "|---|---|---|"]
        lines += [f"| {e['id']} | {e['expected']} | {e['reached']} |" for e in m["errors"]]
    else:
        lines.append("Aucune sur ce jeu de scénarios.")
    lines += ["", "Le détail de chaque scénario est dans `guidance_predictions.csv`."]
    return "\n".join(lines) + "\n"


def write_artifacts(
    out: Path, cases: list[dict[str, Any]], records: list[dict[str, Any]], metrics: dict[str, Any], meta: dict
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "guidance_summary.json").write_text(
        json.dumps({"meta": meta, "metrics": metrics}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (out / "guidance_predictions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            [
                "id",
                "tags",
                "expected",
                "reached",
                "correct",
                "first_label",
                "questions",
                "latency_s",
                "message",
            ]
        )
        for case, r in zip(cases, records, strict=True):
            writer.writerow(
                [
                    case["id"],
                    "|".join(case["tags"]),
                    case["expected"],
                    r["reached"],
                    r["reached"] == case["expected"],
                    r["first_label"],
                    r["questions"],
                    f"{r['latency_s']:.2f}",
                    case["message"],
                ]
            )
    (out / "guidance_report.md").write_text(render_report(metrics, meta), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "sprint-5" / "guidance")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument(
        "--pause",
        type=float,
        default=0.0,
        help="seconds before each message (online engine with rate limits)",
    )
    parser.add_argument("--model-label", default=None, help="model name recorded in the report")
    args = parser.parse_args()

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    cases = dataset["cases"][: args.limit]
    try:
        ready = httpx.get(f"{args.api_url}/ready", timeout=15)
    except httpx.HTTPError as exc:
        print(f"API not reachable at {args.api_url} ({exc.__class__.__name__}). Evaluation NOT executed.")
        return 2
    if ready.status_code != 200:
        print(f"API not ready: {ready.text}. Evaluation NOT executed.")
        return 2

    records = []
    with httpx.Client(timeout=args.timeout) as client:
        for i, case in enumerate(cases, 1):
            r = play(client, args.api_url, case, args.pause)
            records.append(r)
            mark = "ok " if r["reached"] == case["expected"] else "ERR"
            print(
                f"[{i:>2}/{len(cases)}] {mark} {case['id']:<12} {r['latency_s']:6.1f}s "
                f"{r['reached']} ({r['questions']} questions)",
                flush=True,
            )
    metrics = compute_metrics(cases, records)
    path = args.dataset.resolve()
    meta = {
        "executed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "api_url": args.api_url,
        "model": args.model_label or "see LLM_PROVIDER and the model settings of the API",
        "dataset": path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path),
        "dataset_version": dataset["version"],
        "limit": args.limit,
    }
    write_artifacts(args.output, cases, records, metrics, meta)
    print(f"Expected protocol reached: {_score(metrics['overall'])}")
    print(f"Artifacts written to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
