# Assistant Secours IA (Sprint 1)

Secure, multilingual, agentic first aid assistant for Morocco: **academic prototype**.
Sprint 1 delivers the technical foundation and the natural language processing (TALN) module:
a FastAPI backend that classifies a described situation into a *potential* emergency category and
extracts grounded observations, using a **local** LLM (Qwen2.5 via Ollama)
or, optionally, an online one (Groq).

> **Medical safety disclaimer.** This software is an academic prototype. It is **not** medically
> validated, must not be used in a real emergency, and only processes **simulated** data. It never
> produces first aid instructions, diagnoses or treatments: the LLM only classifies and extracts,
> every response is built from validated application objects and predefined text.
> In a real emergency in Morocco call 141 (SAMU) or 15 (Protection civile).

> New to the project? Follow the step-by-step [run and usage guide](docs/setup/run-and-use-guide.md).

## Contents

1. [Sprint 1 objectives](#sprint-1-objectives)
2. [Architecture overview](#architecture-overview)
3. [Prerequisites](#prerequisites)
4. [Installation and startup (Docker Compose)](#installation-and-startup-docker-compose)
5. [Model initialization](#model-initialization)
6. [Using the API](#using-the-api)
7. [Local development without Docker](#local-development-without-docker)
8. [Tests](#tests)
9. [Evaluation](#evaluation)
10. [Troubleshooting](#troubleshooting)
11. [Current limitations](#current-limitations)
12. [Documentation index](#documentation-index)

## Sprint 1 objectives

| Delivered | Where |
|---|---|
| FastAPI backend with `/health`, `/ready`, `POST /api/classify` | `api/app/routes/` |
| Local inference through Ollama, engine-agnostic interface | `api/app/inference/` |
| Closed emergency taxonomy (6 supported + `out_of_scope` + `undetermined`) | `api/app/domain/emergencies/enums.py` |
| Observation extraction grounded in verbatim evidence | `api/app/nlp/extraction.py` |
| Versioned prompts with synthetic few-shot examples | `api/app/nlp/prompts.py` |
| Strict output validation, deterministic business rules, predefined fallbacks | `api/app/guardrails/`, `api/app/domain/emergencies/rules.py` |
| Docker Compose: API + Ollama + Qdrant on an internal network | `docker-compose*.yml` |
| Unit, integration, scenario and security tests | `tests/` |
| Synthetic evaluation dataset (59 cases) and evaluation script | `data/evaluation/`, `scripts/evaluate_classification.py` |

Out of scope for Sprint 1 (later sprints): RAG and protocol repository, embeddings, LangGraph
orchestration, first aid instructions, frontend, speech, GPS, reports, production deployment.

## Architecture overview

```mermaid
flowchart LR
    client["Client (Swagger, curl, future UI)"] -->|"127.0.0.1:8000"| api
    subgraph edge["network: secours_edge"]
        api["secours-api<br/>FastAPI"]
    end
    subgraph backend["network: secours_backend (internal, no Internet)"]
        api -->|"http://ollama:11434"| ollama["secours-ollama<br/>Ollama + qwen2.5:7b"]
        api -->|"http://qdrant:6333"| qdrant["secours-qdrant<br/>Qdrant (connectivity only)"]
    end
```

Classification pipeline:

```text
HTTP request -> Pydantic request validation -> input guardrails (normalization, size, injection signals)
-> prompt construction (versioned) -> Ollama (JSON-schema constrained, temperature 0)
-> strict output parsing (closed enums, no extra fields) -> evidence grounding (unsupported => unknown)
-> deterministic business rules (consistency, missing info, ambiguity) -> controlled response / fallback
```

Details: [docs/architecture/sprint-1-architecture.md](docs/architecture/sprint-1-architecture.md).

## Prerequisites

| Tool | Version used for verification |
|---|---|
| Docker Desktop (Compose v2) | Docker 29.8.1, Compose v5.5.1 |
| Python (for tests, scripts, local dev) | 3.12 (3.11 supported) |
| Git | 2.56 |
| Disk | ~10 GB (Ollama image ~9 GB incl. GPU libraries, model 4.7 GB, API image) |
| RAM | 16 GB recommended for `qwen2.5:7b` on CPU (8 GB: use `qwen2.5:3b`) |

## Installation and startup (Docker Compose)

Commands are given for **Windows PowerShell**; they are identical in bash except where noted.

```powershell
git clone <repository-url> assistant-secours-ia
cd assistant-secours-ia
Copy-Item .env.example .env        # bash: cp .env.example .env
docker compose build
```

**1. Setup phase (needs Internet once):** start Ollama with temporary outbound access and pull the model.

```powershell
docker compose -f docker-compose.yml -f docker-compose.setup.yml up -d ollama
docker compose exec ollama ollama pull qwen2.5:7b
```

**2. Runtime:** start the full stack. Ollama is recreated on the internal-only network.

```powershell
docker compose up -d --force-recreate
docker compose ps
python scripts/check_services.py --classify
```

The model lives in the named volume `secours_ollama_models` and is **not** downloaded again at restart.

**Alternative: reuse a natively installed Ollama** (for example Ollama for Windows that already has the model):

```powershell
docker compose -f docker-compose.yml -f docker-compose.host-ollama.yml up -d api qdrant
```

**Development-only override** exposing Ollama (`127.0.0.1:11435`) and Qdrant (`127.0.0.1:6333`) on loopback:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

Stop: `docker compose down` (volumes are kept; `docker compose down -v` deletes the model and Qdrant data).

## Model initialization

`qwen2.5:7b` (Q4_K_M, 4.7 GB) is the default, chosen after a hardware assessment
(see [docs/setup/model-selection.md](docs/setup/model-selection.md)). Change it with `OLLAMA_MODEL` in `.env`.
To classify with Groq instead of a local model, see
[Using Groq](docs/setup/model-selection.md#using-groq-instead-of-the-local-model-optional).

```powershell
python scripts/setup_model.py --check-only                         # verify, never download
python scripts/setup_model.py --base-url http://localhost:11434    # pull if missing (host Ollama)
```

## Using the API

* Swagger UI: <http://127.0.0.1:8000/docs> (disabled when `APP_ENV=production`)
* OpenAPI: <http://127.0.0.1:8000/openapi.json>

```powershell
# PowerShell 5.1: send UTF-8 bytes explicitly
$body = @{ message = "Une personne est tombée et ne répond plus."; language = "fr" } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/classify -Method Post `
  -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

```bash
curl -s http://127.0.0.1:8000/api/classify -H "Content-Type: application/json" \
  -d '{"message": "طاح وما كيجاوبش", "language": "auto"}'
```

Response returned by the live system (Docker API + qwen2.5:7b) for the message "Il est inconscient, mais je ne sais pas s'il respire.":

```json
{
  "request_id": "d35d7fecda554d2d94e2fe331f23d658",
  "status": "clarification_required",
  "language": "fr",
  "emergency_type": "unconsciousness",
  "candidate_types": [],
  "observations": {
    "consciousness": "unconscious",
    "breathing": "unknown",
    "external_bleeding": "unknown",
    "incident_description": "Il est inconscient",
    "victim_count": null,
    "location": null,
    "reported_signs": [],
    "evidence": {"consciousness": "Il est inconscient"}
  },
  "missing_information": ["breathing"],
  "requires_clarification": true,
  "clarification_questions": ["La personne respire-t-elle normalement ?"],
  "fallback_reason": null,
  "user_message": "Des informations supplémentaires sont nécessaires. ...",
  "warnings": [],
  "prompt_version": "classification-v1.0.0",
  "disclaimer": "Prototype académique non validé médicalement. Ne remplace pas les services d'urgence."
}
```

| HTTP | When |
|---|---|
| 200 | `classified`, `clarification_required`, `out_of_scope` |
| 422 | invalid request (`invalid_json`, `invalid_request`, `unsupported_language`, `unexpected_field`, `message_too_long`, `empty_message`, `message_without_text`) |
| 502 | `technical_failure` / `invalid_model_output` (safe fallback body) |
| 503 | `technical_failure` / `inference_timeout` or `inference_unavailable` (safe fallback body) |

Full reference: [docs/api/classification-api.md](docs/api/classification-api.md).

## Local development without Docker

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1             # bash: source .venv/bin/activate
python -m pip install "./api[dev,eval]"
$env:PYTHONPATH = "api"                  # bash: export PYTHONPATH=api
uvicorn main:app --app-dir api --reload --port 8000
```

With a host Ollama the defaults (`OLLAMA_BASE_URL=http://localhost:11434`) work as is.

## Tests

```powershell
python -m pytest                          # unit + integration + scenarios + security (no LLM needed)
ruff check api tests scripts data
ruff format --check api tests scripts data
```

Live tests (real Ollama and Qdrant; Qdrant must be reachable, e.g. dev override):

```powershell
$env:RUN_LIVE_TESTS = "1"; $env:OLLAMA_BASE_URL = "http://localhost:11434"; $env:QDRANT_URL = "http://localhost:6333"
python -m pytest -m live -s
```

The default suite uses a mocked inference client: it verifies application behaviour (validation,
grounding, fallbacks, output enforcement), **not** the model's accuracy or its resistance to prompt
injection. Those are measured by the live tests and the evaluation.

GitHub runs the same checks on every pull request (`.github/workflows/ci.yml`), builds the chatbot and
starts the deployment images. It never calls a real model.

## Evaluation

```powershell
python scripts/evaluate_classification.py --model-label "qwen2.5:7b"
python scripts/evaluate_classification.py --limit 5     # quick smoke run
```

Runs `data/evaluation/classification_cases.json` against the running API and writes
`results/sprint-1/` (`evaluation_summary.json`, `predictions.csv`, `confusion_matrix.png`,
`evaluation_report.md`). The dataset is edited in `data/evaluation/cases.src.tsv` and rebuilt with
`python data/evaluation/build_cases.py`. Metric conventions are documented in the script and report.

The guided mode and the English messages have their own datasets and results:
[docs/evaluation/protocol.md](docs/evaluation/protocol.md).

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `/ready` returns 503 with `model_available: false` | Model not pulled in this Ollama: run the setup phase. |
| `ollama pull` fails inside the container with a network error | Runtime network is internal: use `docker-compose.setup.yml`. |
| Classification answers 503 `inference_timeout` | CPU inference is slow; raise `OLLAMA_INFERENCE_TIMEOUT_S` or use `qwen2.5:3b`. First call also loads the model (10 to 100 s). |
| Accents or Arabic garbled in PowerShell output | Use PowerShell 7, or send UTF-8 bytes as shown above. |
| Port 8000 already used | Set `API_PORT` in `.env`. |
| Port 11434 conflict | The container does not publish 11434; the dev override uses 11435. |
| `pip install -e` builds but `import app` fails (Windows app-virtualized folders) | Use the non-editable install plus `PYTHONPATH=api` as documented. |
| `ollama pull` in the container loops on `connection refused` to a `r2.cloudflarestorage.com` URL | The Docker VM cannot reach the registry CDN (proxy/firewall). Retry later (download resumes) or use `docker-compose.host-ollama.yml`. |

## Current limitations

* Not medically validated; dataset labels are engineering annotations on synthetic messages.
* CPU-only inference on the reference laptop: about 20 to 25 s per warm request with `qwen2.5:7b`.
* Language detection and Darija coverage are evaluated only on the small synthetic dataset.
* Qdrant is deployed and reachable but unused by the classifier (RAG is Sprint 2).
* Emergency numbers and predefined messages need review by a qualified referent.
* No authentication or rate limiting (local prototype bound to 127.0.0.1).

## Documentation index

* Architecture: [docs/architecture/sprint-1-architecture.md](docs/architecture/sprint-1-architecture.md)
* Step-by-step guidance (LangGraph, `POST /api/guide`): [docs/architecture/guidance-workflow.md](docs/architecture/guidance-workflow.md)
* Voice and location (`POST /api/transcribe`), what leaves the computer: [docs/architecture/voice-and-location.md](docs/architecture/voice-and-location.md)
* First aid report (`POST /api/guide/report`), where the data are kept: [docs/architecture/first-aid-report.md](docs/architecture/first-aid-report.md)
* Deployment (one address for the chatbot and the API): [docs/setup/deployment.md](docs/setup/deployment.md)
* Evaluation, how and with which results: [docs/evaluation/protocol.md](docs/evaluation/protocol.md)
* Medical review, **not done yet**: [docs/validation/README.md](docs/validation/README.md)
* API: [docs/api/classification-api.md](docs/api/classification-api.md)
* **Step-by-step run and usage guide: [docs/setup/run-and-use-guide.md](docs/setup/run-and-use-guide.md)**
* **Run and usage guide: [docs/setup/run-and-use-guide.md](docs/setup/run-and-use-guide.md)**
* Setup: [installation](docs/setup/installation.md), [dependencies](docs/setup/dependencies.md),
  [model selection](docs/setup/model-selection.md), [Git workflow](docs/setup/git-workflow.md)
* Sprint 1 (FR): [état d'avancement](docs/sprint-1/etat-avancement.md), [backlog](docs/sprint-1/backlog.md)
* Results: [results/sprint-1/](results/sprint-1/), [results/sprint-2/](results/sprint-2/), [results/sprint-5/](results/sprint-5/)
