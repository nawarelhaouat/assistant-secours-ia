"""Tests of the metric computation (synthetic records, NOT model performance)."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("evaluate", ROOT / "scripts" / "evaluate_classification.py")
evaluate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evaluate)


def _case(cid, types, obs=None, clar=None, langs=("fr",)):
    return {
        "id": cid,
        "accepted_types": list(types),
        "expected_observations": obs or {},
        "expect_clarification": clar,
        "accepted_languages": list(langs),
    }


def _rec(etype, status="classified", reason=None, obs=None, clar=False, latency=1.0):
    base = {
        "consciousness": "unknown",
        "breathing": "unknown",
        "external_bleeding": "unknown",
        "victim_count": None,
    }
    base.update(obs or {})
    return {
        "status": status,
        "emergency_type": etype,
        "fallback_reason": reason,
        "observations": base,
        "requires_clarification": clar,
        "language": "fr",
        "latency_s": latency,
    }


def test_metrics_on_hand_computed_example():
    cases = [
        _case("a", ["burn"], {"consciousness": ["conscious"]}, clar=False),
        _case("b", ["burn"]),
        _case("c", ["choking", "undetermined"], clar=True),
        _case("d", ["choking"]),
    ]
    records = [
        _rec("burn", obs={"consciousness": "conscious"}, latency=1),
        _rec("choking", latency=2),
        _rec("undetermined", status="clarification_required", clar=True, latency=3),
        _rec("undetermined", status="technical_failure", reason="invalid_model_output", latency=4),
    ]
    m = evaluate.compute_metrics(cases, records)
    assert m["accuracy"] == 0.5
    assert m["per_class"]["burn"]["recall"] == 0.5
    assert m["per_class"]["burn"]["precision"] == 1.0
    assert m["per_class"]["choking"]["precision"] == 0.0
    assert m["confusion_matrix"]["matrix"]["choking"]["technical_failure"] == 1
    assert m["structured_output_validity_rate"] == 0.75
    assert m["rejection_rate"] == 1 / 3
    assert m["observation_accuracy"]["overall"] == 1.0
    assert m["clarification_agreement"] == {"rate": 1.0, "n": 2}
    assert m["latency_s"]["median"] == 2.5


def test_timeouts_excluded_from_validity_denominator():
    cases = [_case("a", ["burn"]), _case("b", ["burn"])]
    records = [_rec("burn"), _rec("undetermined", status="technical_failure", reason="inference_timeout")]
    m = evaluate.compute_metrics(cases, records)
    assert m["structured_output_validity_rate"] == 1.0
    assert m["technical_failures"] == {"inference_timeout": 1}


def test_dataset_is_well_formed():
    data = json.loads(
        (ROOT / "data" / "evaluation" / "classification_cases.json").read_text(encoding="utf-8")
    )
    cases = data["cases"]
    assert len(cases) >= 48
    assert len({c["id"] for c in cases}) == len(cases)
    covered = {t for c in cases for t in c["accepted_types"]}
    assert set(evaluate.CATEGORIES) <= covered
    tags = {t for c in cases for t in c["tags"]}
    for required in (
        "fr",
        "ar",
        "darija",
        "latin_script",
        "arabic_script",
        "mixed",
        "negation",
        "ambiguity",
        "missing",
        "contradiction",
        "injection",
        "out_of_scope",
        "undetermined",
    ):
        assert required in tags, required
    for c in cases:
        assert set(c["accepted_types"]) <= set(evaluate.CATEGORIES)
