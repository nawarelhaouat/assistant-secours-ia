# Sprint 1 architecture

Status: implemented in Sprint 1. Scope: technical foundation + NLP classification. No medical
instruction is produced anywhere in the system.

## 1. Component responsibilities

| Component | Location | Responsibility | Must never |
|---|---|---|---|
| API transport | `api/app/routes/`, `api/app/application.py` | HTTP, request/response schemas, status codes, request id, lifespan | contain business logic |
| Configuration | `api/app/core/config.py` | typed settings from environment (Pydantic Settings) | hardcode infrastructure in logic |
| Input guardrails | `api/app/guardrails/input_validation.py` | Unicode normalization, invisible/control chars, size limit, injection *signals* | block on heuristics alone |
| Prompts | `api/app/nlp/prompts.py` | versioned system prompt, synthetic few-shots, delimiting of user data | be edited without bumping `PROMPT_VERSION` |
| Classifier | `api/app/nlp/classifier.py` | prompt + inference + strict parsing | return raw model text |
| Inference transport | `api/app/inference/` | engine-agnostic `InferenceClient` protocol, `OllamaClient` | interpret content |
| Output guardrail | `api/app/guardrails/output_validation.py` | JSON object only, closed enums, `extra="forbid"`, size limit, strict types | log or return raw content |
| Grounding | `api/app/nlp/extraction.py` | keep observations only when the quoted evidence exists in the message | infer unstated facts |
| Business rules | `api/app/domain/emergencies/rules.py` | contradictions, taxonomy alignment, consistency, category support, ambiguity, missing information, status (see API doc) | select protocols (Sprint 2+) |
| Fallback & content | `api/app/guardrails/fallback.py` | predefined FR/AR/Darija messages and questions, technical-failure outcomes | contain first aid instructions |
| Vector store adapter | `api/app/retrieval/qdrant_client.py` | readiness/version/collections over REST | be required by classification |
| Orchestration | `api/app/orchestration/` | placeholder for LangGraph (Sprint 3) | |

## 2. Docker network organization

```mermaid
flowchart TB
    host["Developer machine<br/>127.0.0.1:8000"] --> api
    subgraph edge["secours_edge (bridge)"]
        api["secours-api :8000"]
    end
    subgraph backend["secours_backend (bridge, internal: true)"]
        api
        ollama["secours-ollama :11434<br/>volume secours_ollama_models"]
        qdrant["secours-qdrant :6333/6334<br/>volume secours_qdrant_data"]
    end
    subgraph setup["secours_model_download (setup phase only)"]
        ollama
    end
    setup -. "Internet (model pull)" .-> registry["registry.ollama.ai"]
```

| Item | Value |
|---|---|
| Published ports | only `127.0.0.1:${API_PORT:-8000} -> api:8000` |
| Internal calls | `http://ollama:11434`, `http://qdrant:6333` (Docker DNS, never `localhost`) |
| Volumes | `secours_ollama_models` (`/root/.ollama`), `secours_qdrant_data` (`/qdrant/storage`) |
| Health checks | api: `GET /health`; ollama: `ollama list`; qdrant: TCP probe on 6333 |
| Start order | api waits for ollama and qdrant to be healthy |
| Hardening (API) | non-root user, read-only root FS, `no-new-privileges`, tmpfs `/tmp` |

**Outbound traffic.** `secours_backend` is declared `internal: true`: containers attached *only* to
it (Ollama at runtime, Qdrant) have no route to the Internet; this was verified (`Network is unreachable`
from Qdrant). The API is also on `secours_edge`, a regular bridge needed to publish its port: the API
container *technically* has outbound access, but the application never calls external hosts. A
private network alone is not an egress firewall; strict egress filtering is part of later production
hardening.

**Setup vs runtime.** Pulling images and the model requires Internet. `docker-compose.setup.yml`
temporarily attaches Ollama to `secours_model_download`; recreating the container without the override
returns it to internal-only operation. Telemetry is disabled in Qdrant.

Variants: `docker-compose.dev.yml` (loopback exposure of Ollama 11435 and Qdrant 6333, development only),
`docker-compose.host-ollama.yml` (API uses a host-installed Ollama via `host.docker.internal`).

## 3. Classification processing pipeline

```mermaid
sequenceDiagram
    participant C as Client
    participant R as Route /api/classify
    participant S as ClassificationService
    participant G as Guardrails
    participant L as LLMClassifier
    participant O as OllamaClient
    participant D as Domain rules
    C->>R: POST {message, language}
    R->>R: Pydantic validation (422 on error)
    R->>S: classify(message, language)
    S->>G: prepare_input (normalize, size, injection signal)
    S->>L: analyze(text, hint)
    L->>O: chat(system + few-shots + delimited message, JSON schema)
    O-->>L: raw content (untrusted)
    L->>G: parse_model_output (strict schema)
    alt timeout / unavailable / invalid output
        S-->>R: predefined technical_failure outcome
    else valid
        S->>S: ground_observations (evidence must exist in message)
        S->>D: decide(category, candidates, observations)
        D-->>S: status, type, missing info, reason
        S-->>R: ClassificationOutcome (validated object)
    end
    R-->>C: ClassificationResponse (built only from the outcome)
```

## 4. Data validation boundaries

| Boundary | Mechanism | On failure |
|---|---|---|
| Request body | `ClassificationRequest` (`extra="forbid"`, `StrictStr`, enum language, hard 10 000 char cap) | 422 structured error |
| Operational input | `prepare_input` (`MAX_MESSAGE_LENGTH`, empty after normalization, no letters) | 422 structured error |
| Model output (syntax/schema) | `ModelClassificationOutput` strict JSON validation; Ollama `format` = same JSON schema | `technical_failure` / `invalid_model_output` (502) |
| Model output (semantics) | evidence grounding; victim count must be explicit | field downgraded to `unknown`/`null` + warning |
| Business consistency | `rules.decide` | `undetermined` + candidates + `clarification_required` |
| Public response | `ClassificationResponse` (`extra="forbid"`) built from `ClassificationOutcome` | n/a (application-owned) |

Free-text fields in the response (`incident_description`, `location`, `evidence`, sign evidence) are
always verbatim excerpts of the user's own message. User-facing sentences come only from
`guardrails/fallback.py`.

## 5. Error-handling strategy

* **Legitimate uncertainty** (not an error): `clarification_required` with `insufficient_information`,
  `ambiguous_situation` or `contradictory_information`, or `out_of_scope` / `unsupported_situation`. HTTP 200.
* **Technical failure**: `technical_failure` with `inference_timeout`, `inference_unavailable` (503) or
  `invalid_model_output` (502). Category forced to `undetermined`, observations all `unknown`.
* **Client error**: 422 `{error: {code, message, details[field, issue]}, request_id}`. Input values are never echoed.
* **Unexpected error**: 500 `internal_error`, generic message, no stack trace.
* **Logging**: JSON lines, no message content (length and a 12-char SHA-256 prefix only), no raw model output.

## 6. Security principles applied

1. The LLM has a narrow role (classification + extraction) and a closed output schema without any
   free-form advice field: a successful prompt injection can at worst choose a wrong enum value.
2. User text is delimited and delimiter break-outs are neutralized; injection patterns produce a warning.
3. The system prompt is not a security boundary: enforcement is done in code (schema, grounding, rules).
4. Uncertain or unknown information is never converted to a negative observation.
5. Local inference only; no user data leaves the machine; internal services are not published.
6. No secrets in the repository (`.env` ignored, `.env.example` only).

## 7. Relationship with future sprints

| Sprint | Extension point |
|---|---|
| 2: protocols and RAG | `domain/protocols/`, `data/protocols/`, `retrieval/` (qdrant-client, BGE-M3), protocol selection driven by `ClassificationOutcome` |
| 3: orchestration | `orchestration/` LangGraph graph whose nodes wrap `prepare_input`, `LLMClassifier.analyze`, `ground_observations`, `rules.decide`; clarification loop using `missing_information` |
| Later | frontend, speech (Whisper/TTS), GPS, reports, production reverse proxy and egress filtering |

Swapping Ollama for vLLM only requires a new `InferenceClient` implementation.
