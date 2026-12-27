# Dependencies and versions

Resolved together and verified on 2026-12-14 (Windows 10, Python 3.12.10). Pinned in `api/pyproject.toml`.

| Package | Version | Role |
|---|---|---|
| fastapi | 0.168.0 | web framework, OpenAPI/Swagger |
| starlette | 1.10.0 | ASGI toolkit (FastAPI dependency, pinned explicitly) |
| uvicorn | 0.57.0 | ASGI server |
| pydantic | 2.14.4 | validation (v2) |
| pydantic-settings | 2.16.4 | environment configuration |
| httpx | 0.29.0 | async HTTP to Ollama and Qdrant |
| langgraph | 1.3.6 | workflow of the assistant (graph of Python functions, session state) |
| pyyaml | 6.0.5 | structured protocols and corpus manifest |
| sherpa-onnx | 2.0.4 | speech recognition: Whisper and voice detection, on the machine (added 2026-12-27) |
| pytest | 9.2.0 | tests (extra `dev`) |
| pytest-asyncio | 1.5.0 | async tests (extra `dev`) |
| ruff | 0.17.7 | lint + format (extra `dev`) |
| matplotlib | 3.11.2 | confusion matrix image (extra `eval`) |

Container images (pinned in `docker-compose.yml`, overridable in `.env`):

| Image | Tag |
|---|---|
| python (API base) | 3.12-slim |
| ollama/ollama | 0.35.1 |
| qdrant/qdrant | v1.19.1 |

Speech model (installed by `scripts/setup_speech.py`): Whisper large-v3-turbo int8 and Silero VAD, from the
[sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models), SHA-256 checked.

Notes:
* `qdrant-client` is intentionally not used in Sprint 1 (a 30-line REST adapter is enough for
  connectivity); it will be introduced with ingestion/retrieval in Sprint 2.
* Starlette emits a deprecation warning recommending `httpx2` for its `TestClient`; it does not affect
  behaviour and will be revisited when FastAPI updates its test client.
* LangGraph is not a Sprint 1 dependency.
