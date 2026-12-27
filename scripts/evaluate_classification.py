"""Run the synthetic evaluation dataset against the live classification API.

Usage:
    python scripts/evaluate_classification.py                       # API at http://127.0.0.1:8000
    python scripts/evaluate_classification.py --limit 5             # quick smoke run
    python scripts/evaluate_classification.py --output results/sprint-1

Only real predictions returned by the running system are scored. No result is
ever produced from mocks. If the API is not ready, the script stops.

Metric conventions (also written into evaluation_report.md):
* A prediction is correct when ``emergency_type`` is in the case's ``accepted_types``.
* Confusion matrix / per-class metrics: the reference label is the predicted label
  when correct, otherwise the first accepted type. Technical failures get the
  extra column ``technical_failure`` and always count as errors.
* Rejection (abstention) rate: share of answered cases predicted ``undetermined``.
* Structured output validity: share of cases where the model answered and the
  answer passed schema validation (timeouts/unavailability excluded from the
  denominator, counted separately).
* Observation accuracy: per field, over cases that specify the field; technical
  failures count as mismatches.
* Latency: client-side wall time of each HTTP request (includes API overhead).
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
DATASET = ROOT / "data" / "evaluation" / "classification_cases.json"
CATEGORIES = [
    "cardiac_arrest",
    "choking",
    "external_bleeding",
    "burn",
    "unconsciousness",
    "suspected_stroke",
    "out_of_scope",
    "undetermined",
]
FAILURE = "technical_failure"
OBS_FIELDS = ("consciousness", "breathing", "external_bleeding", "victim_count")


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return float("nan")
    k = (len(ordered) - 1) * pct / 100
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def predicted_label(record: dict[str, Any]) -> str:
    return FAILURE if record["status"] == FAILURE else record["emergency_type"]


def compute_metrics(cases: list[dict[str, Any]], records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute all metrics from real predictions (``records`` aligned with ``cases``)."""
    n = len(records)
    labels = [*CATEGORIES, FAILURE]
    matrix = {g: dict.fromkeys(labels, 0) for g in CATEGORIES}
    correct = 0
    for case, rec in zip(cases, records, strict=True):
        pred = predicted_label(rec)
        ok = pred in case["accepted_types"]
        correct += ok
        gold = pred if ok else case["accepted_types"][0]
        matrix[gold][pred] += 1

    per_class: dict[str, dict[str, float]] = {}
    for c in CATEGORIES:
        tp = matrix[c][c]
        fp = sum(matrix[g][c] for g in CATEGORIES if g != c)
        fn = sum(matrix[c][p] for p in labels if p != c)
        support = tp + fn
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[c] = {"precision": precision, "recall": recall, "f1": f1, "support": support}
    supported = [c for c in CATEGORIES if per_class[c]["support"] > 0]
    macro_f1 = sum(per_class[c]["f1"] for c in supported) / len(supported) if supported else 0.0

    reasons = Counter(r["fallback_reason"] for r in records if r["status"] == FAILURE)
    answered = [r for r in records if r["status"] != FAILURE]
    model_answered = n - reasons["inference_timeout"] - reasons["inference_unavailable"]
    invalid = reasons["invalid_model_output"]

    obs_scores: dict[str, dict[str, float]] = {}
    for field in OBS_FIELDS:
        scored = [
            (case, rec)
            for case, rec in zip(cases, records, strict=True)
            if field in case["expected_observations"]
        ]
        hits = sum(
            rec["status"] != FAILURE
            and rec["observations"].get(field) in case["expected_observations"][field]
            for case, rec in scored
        )
        if scored:
            obs_scores[field] = {"accuracy": hits / len(scored), "n": len(scored)}
    total_obs = sum(v["n"] for v in obs_scores.values())

    lang_hits = sum(
        rec["status"] != FAILURE and rec["language"] in case["accepted_languages"]
        for case, rec in zip(cases, records, strict=True)
    )
    clar_cases = [
        (c, r) for c, r in zip(cases, records, strict=True) if c["expect_clarification"] is not None
    ]
    clar_hits = sum(r["requires_clarification"] == c["expect_clarification"] for c, r in clar_cases)
    latencies = [r["latency_s"] for r in records]

    return {
        "n_cases": n,
        "accuracy": correct / n if n else 0.0,
        "macro_f1": macro_f1,
        "per_class": per_class,
        "confusion_matrix": {"labels_true": CATEGORIES, "labels_pred": labels, "matrix": matrix},
        "rejection_rate": (sum(r["emergency_type"] == "undetermined" for r in answered) / len(answered))
        if answered
        else 0.0,
        "technical_failures": dict(reasons),
        "structured_output_validity_rate": (model_answered - invalid) / model_answered
        if model_answered
        else 0.0,
        "observation_accuracy": {
            "per_field": obs_scores,
            "overall": (sum(v["accuracy"] * v["n"] for v in obs_scores.values()) / total_obs)
            if total_obs
            else None,
        },
        "language_accuracy": lang_hits / n if n else 0.0,
        "clarification_agreement": {
            "rate": clar_hits / len(clar_cases) if clar_cases else None,
            "n": len(clar_cases),
        },
        "latency_s": {
            "mean": statistics.fmean(latencies) if latencies else None,
            "median": statistics.median(latencies) if latencies else None,
            "p95": percentile(latencies, 95) if latencies else None,
            "max": max(latencies) if latencies else None,
        },
    }


def run_cases(
    api_url: str, cases: list[dict[str, Any]], timeout: float, pause: float = 0.0
) -> list[dict[str, Any]]:
    records = []
    with httpx.Client(timeout=timeout) as client:
        for i, case in enumerate(cases, 1):
            if pause and i > 1:
                time.sleep(pause)
            started = time.perf_counter()
            response = client.post(
                f"{api_url}/api/classify", json={"message": case["message"], "language": "auto"}
            )
            latency = time.perf_counter() - started
            body = response.json()
            if "status" not in body:  # request rejected by validation: record as such, never invent
                raise RuntimeError(f"case {case['id']} rejected by API: {body}")
            rec = {
                "id": case["id"],
                "http_status": response.status_code,
                "latency_s": latency,
                "status": body["status"],
                "language": body["language"],
                "emergency_type": body["emergency_type"],
                "candidate_types": body["candidate_types"],
                "observations": body["observations"],
                "requires_clarification": body["requires_clarification"],
                "fallback_reason": body["fallback_reason"],
                "warnings": body["warnings"],
                "prompt_version": body["prompt_version"],
            }
            records.append(rec)
            mark = "ok " if predicted_label(rec) in case["accepted_types"] else "ERR"
            print(
                f"[{i:>2}/{len(cases)}] {mark} {case['id']:<14} {latency:6.1f}s {predicted_label(rec)}",
                flush=True,
            )
    return records


def write_artifacts(
    out: Path, cases: list[dict[str, Any]], records: list[dict[str, Any]], metrics: dict[str, Any], meta: dict
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "evaluation_summary.json").write_text(
        json.dumps({"meta": meta, "metrics": metrics}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out / "predictions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "id",
                "tags",
                "accepted_types",
                "predicted",
                "correct",
                "status",
                "fallback_reason",
                "language",
                "consciousness",
                "breathing",
                "external_bleeding",
                "victim_count",
                "requires_clarification",
                "candidate_types",
                "warnings",
                "latency_s",
                "message",
            ]
        )
        for case, rec in zip(cases, records, strict=True):
            obs = rec["observations"]
            writer.writerow(
                [
                    case["id"],
                    "|".join(case["tags"]),
                    "|".join(case["accepted_types"]),
                    predicted_label(rec),
                    predicted_label(rec) in case["accepted_types"],
                    rec["status"],
                    rec["fallback_reason"],
                    rec["language"],
                    obs["consciousness"],
                    obs["breathing"],
                    obs["external_bleeding"],
                    obs["victim_count"],
                    rec["requires_clarification"],
                    "|".join(rec["candidate_types"]),
                    "|".join(rec["warnings"]),
                    f"{rec['latency_s']:.2f}",
                    case["message"],
                ]
            )
    png_written = plot_confusion(out / "confusion_matrix.png", metrics["confusion_matrix"])
    (out / "evaluation_report.md").write_text(render_report(metrics, meta, png_written), encoding="utf-8")


def plot_confusion(path: Path, cm: dict[str, Any]) -> bool:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: confusion_matrix.png skipped (pip install './api[eval]')")
        return False
    rows, cols = cm["labels_true"], cm["labels_pred"]
    data = [[cm["matrix"][r][c] for c in cols] for r in rows]
    fig, ax = plt.subplots(figsize=(9, 7))
    im = ax.imshow(data, cmap="Blues")
    ax.set_xticks(range(len(cols)), cols, rotation=45, ha="right")
    ax.set_yticks(range(len(rows)), rows)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Reference (see conventions)")
    ax.set_title("Confusion matrix (synthetic dataset)")
    peak = max(max(r) for r in data) or 1
    for i, row in enumerate(data):
        for j, value in enumerate(row):
            if value:
                ax.text(
                    j, i, str(value), ha="center", va="center", color="white" if value > peak / 2 else "black"
                )
    fig.colorbar(im, ax=ax)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return True


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f} %"


def render_report(m: dict[str, Any], meta: dict[str, Any], png: bool) -> str:
    lines = [
        f"# Rapport d'évaluation expérimentale : {meta['dataset_name']}",
        "",
        f"- Date d'exécution : {meta['executed_at']}",
        f"- Modèle : `{meta['model']}` | Version du prompt : `{meta['prompt_version']}`",
        f"- Cible : {meta['api_url']} | Jeu de données : `{meta['dataset']}` v{meta['dataset_version']}",
        f"- Nombre de cas : {m['n_cases']}",
        "",
        "> Données synthétiques et annotations d'ingénierie non validées médicalement. "
        "Ces chiffres décrivent le prototype sur ce jeu de test uniquement.",
        "",
        "## Métriques globales",
        "",
        "| Métrique | Valeur |",
        "|---|---|",
        f"| Exactitude (catégorie acceptée) | {_pct(m['accuracy'])} |",
        f"| F1 macro | {m['macro_f1']:.3f} |",
        f"| Taux de rejet (`undetermined`) | {_pct(m['rejection_rate'])} |",
        f"| Validité des sorties structurées | {_pct(m['structured_output_validity_rate'])} |",
        f"| Exactitude des observations (globale) | {_pct(m['observation_accuracy']['overall'])} |",
        f"| Exactitude de la langue | {_pct(m['language_accuracy'])} |",
        f"| Accord sur la demande de clarification | {_pct(m['clarification_agreement']['rate'])} "
        f"(n={m['clarification_agreement']['n']}) |",
        f"| Défaillances techniques | {m['technical_failures'] or 'aucune'} |",
        f"| Latence moyenne / médiane / P95 / max | {m['latency_s']['mean']:.1f} s / "
        f"{m['latency_s']['median']:.1f} s / {m['latency_s']['p95']:.1f} s / {m['latency_s']['max']:.1f} s |",
        "",
        "## Métriques par catégorie",
        "",
        "| Catégorie | Précision | Rappel | F1 | Support |",
        "|---|---|---|---|---|",
    ]
    for c, v in m["per_class"].items():
        lines.append(f"| {c} | {v['precision']:.2f} | {v['recall']:.2f} | {v['f1']:.2f} | {v['support']} |")
    lines += ["", "## Exactitude par observation", "", "| Champ | Exactitude | n |", "|---|---|---|"]
    for f, v in m["observation_accuracy"]["per_field"].items():
        lines.append(f"| {f} | {_pct(v['accuracy'])} | {v['n']} |")
    lines += [
        "",
        "## Matrice de confusion",
        "",
        "![Matrice de confusion](confusion_matrix.png)" if png else "(image non générée : matplotlib absent)",
        "",
        "## Conventions de calcul",
        "",
        "- Une prédiction est correcte si la catégorie retournée figure dans `accepted_types`.",
        "- Pour la matrice et les métriques par classe, l'étiquette de référence est la prédiction "
        "si elle est acceptée, sinon la première catégorie acceptée.",
        "- Les défaillances techniques forment une colonne `technical_failure` et comptent comme erreurs.",
        "- Le taux de rejet est calculé sur les cas ayant reçu une réponse non technique.",
        "- La validité structurée exclut du dénominateur les délais dépassés et l'indisponibilité.",
        "- Les latences sont mesurées côté client (requête HTTP complète).",
        "",
        "Le détail cas par cas figure dans `predictions.csv`.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "sprint-1")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument(
        "--pause", type=float, default=0.0, help="seconds between cases (online engine with rate limits)"
    )
    parser.add_argument("--model-label", default=None, help="model name recorded in the report")
    args = parser.parse_args()

    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    cases = dataset["cases"][: args.limit] if args.limit else dataset["cases"]

    try:
        ready = httpx.get(f"{args.api_url}/ready", timeout=15)
    except httpx.HTTPError as exc:
        print(f"API not reachable at {args.api_url} ({exc.__class__.__name__}). Evaluation NOT executed.")
        return 2
    if ready.status_code != 200:
        print(f"API not ready: {ready.text}. Evaluation NOT executed.")
        return 2

    started = time.perf_counter()
    records = run_cases(args.api_url, cases, args.timeout, args.pause)
    metrics = compute_metrics(cases, records)
    meta = {
        "executed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "duration_s": round(time.perf_counter() - started, 1),
        "api_url": args.api_url,
        "model": args.model_label or "see LLM_PROVIDER and the model settings of the API",
        "prompt_version": records[0]["prompt_version"] if records else None,
        "dataset": str(args.dataset.relative_to(ROOT))
        if args.dataset.is_relative_to(ROOT)
        else str(args.dataset),
        "dataset_name": dataset.get("name"),
        "dataset_version": dataset.get("version"),
        "limit": args.limit,
    }
    write_artifacts(args.output, cases, records, metrics, meta)
    print(
        json.dumps({k: metrics[k] for k in ("accuracy", "macro_f1", "rejection_rate", "latency_s")}, indent=2)
    )
    print(f"Artifacts written to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
