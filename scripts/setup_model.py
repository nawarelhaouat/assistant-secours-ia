"""Download (once) and verify the configured Ollama model.

Usage:
    python scripts/setup_model.py                      # uses OLLAMA_BASE_URL / OLLAMA_MODEL or defaults
    python scripts/setup_model.py --base-url http://localhost:11435 --model qwen2.5:7b
    python scripts/setup_model.py --check-only

With Docker Compose, the Ollama container has no Internet access at runtime;
pulling is done during the setup phase (see docs/setup/installation.md):
    docker compose -f docker-compose.yml -f docker-compose.setup.yml up -d ollama
    docker compose exec ollama ollama pull qwen2.5:7b
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import httpx


def model_present(client: httpx.Client, base_url: str, model: str) -> bool:
    response = client.get(f"{base_url}/api/tags", timeout=10)
    response.raise_for_status()
    names = {m["name"] for m in response.json().get("models", [])}
    return model in names or f"{model}:latest" in names


def pull(client: httpx.Client, base_url: str, model: str) -> None:
    last = ""
    with client.stream("POST", f"{base_url}/api/pull", json={"model": model}, timeout=None) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                continue
            event = json.loads(line)
            if "error" in event:
                raise RuntimeError(event["error"])
            status = event.get("status", "")
            if event.get("total"):
                pct = 100 * event.get("completed", 0) / event["total"]
                status = f"{status} {pct:5.1f}%"
            if status != last:
                print(f"  {status}", flush=True)
                last = status


def warm_up(client: httpx.Client, base_url: str, model: str) -> float:
    started = time.perf_counter()
    response = client.post(
        f"{base_url}/api/generate",
        json={"model": model, "prompt": "OK", "stream": False, "options": {"num_predict": 1}},
        timeout=600,
    )
    response.raise_for_status()
    return time.perf_counter() - started


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base-url", default=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "qwen2.5:7b"))
    parser.add_argument("--check-only", action="store_true", help="only verify presence, never download")
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")

    with httpx.Client() as client:
        try:
            present = model_present(client, base_url, args.model)
        except httpx.HTTPError as exc:
            print(f"[FAIL] Ollama not reachable at {base_url}: {exc.__class__.__name__}")
            return 2
        if present:
            print(f"[OK] model {args.model} already available at {base_url} (no download)")
        elif args.check_only:
            print(f"[FAIL] model {args.model} is not available at {base_url}")
            return 1
        else:
            print(f"[..] pulling {args.model} from the Ollama registry (setup phase, needs Internet)")
            pull(client, base_url, args.model)
            print(f"[OK] model {args.model} pulled")
        elapsed = warm_up(client, base_url, args.model)
        print(f"[OK] model loaded and answered in {elapsed:.1f}s (includes load time)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
