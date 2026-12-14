"""Verify the running stack: API health/readiness, optional direct Ollama/Qdrant checks.

Usage:
    python scripts/check_services.py                         # API on http://127.0.0.1:8000
    python scripts/check_services.py --classify              # also sends one simulated message
    python scripts/check_services.py --ollama-url http://localhost:11435 --qdrant-url http://localhost:6333
                                                             # direct checks (dev override only)
Exit code 0 when every requested check passes.
"""

from __future__ import annotations

import argparse
import sys
import time

import httpx

SAMPLE = {"message": "Une personne est tombée et ne répond plus.", "language": "fr"}


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(f"[{'OK' if ok else 'FAIL'}] {name}{' - ' + detail if detail else ''}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--ollama-url", default=None)
    parser.add_argument("--qdrant-url", default=None)
    parser.add_argument("--classify", action="store_true")
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args()
    results: list[bool] = []

    with httpx.Client(timeout=10) as client:
        try:
            r = client.get(f"{args.api_url}/health")
            results.append(check("API /health", r.status_code == 200, r.text))
            r = client.get(f"{args.api_url}/ready")
            body = r.json()
            results.append(check("API /ready", r.status_code == 200, str(body)))
            results.append(check("API -> Ollama", body["checks"]["inference"]["status"] == "up"))
            results.append(check("Model available", bool(body["checks"]["inference"]["model_available"])))
            results.append(check("API -> Qdrant", body["checks"]["vector_store"]["status"] == "up"))
            r = client.get(f"{args.api_url}/docs")
            results.append(check("Swagger UI /docs", r.status_code == 200))
        except httpx.HTTPError as exc:
            results.append(check("API reachable", False, exc.__class__.__name__))

        if args.ollama_url:
            try:
                r = client.get(f"{args.ollama_url.rstrip('/')}/api/version")
                results.append(check("Ollama direct", r.status_code == 200, r.text))
            except httpx.HTTPError as exc:
                results.append(check("Ollama direct", False, exc.__class__.__name__))
        if args.qdrant_url:
            try:
                r = client.get(f"{args.qdrant_url.rstrip('/')}/readyz")
                results.append(check("Qdrant direct", r.status_code == 200, r.text.strip()))
            except httpx.HTTPError as exc:
                results.append(check("Qdrant direct", False, exc.__class__.__name__))

        if args.classify:
            started = time.perf_counter()
            try:
                r = client.post(f"{args.api_url}/api/classify", json=SAMPLE, timeout=args.timeout)
                elapsed = time.perf_counter() - started
                body = r.json()
                results.append(
                    check(
                        "Classification",
                        r.status_code == 200,
                        f"{elapsed:.1f}s status={body.get('status')} type={body.get('emergency_type')}",
                    )
                )
            except httpx.HTTPError as exc:
                results.append(check("Classification", False, exc.__class__.__name__))

    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
