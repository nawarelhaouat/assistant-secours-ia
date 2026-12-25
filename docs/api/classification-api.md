# Classification API (v0.1.0, Sprint 1)

Base URL (local): `http://127.0.0.1:8000`. Interactive documentation: `/docs` (Swagger UI), `/redoc`,
`/openapi.json` (disabled when `APP_ENV=production`). All responses are `application/json; charset=utf-8`
and carry an `X-Request-ID` header.

> The API returns a *potential* emergency category and observations. It never returns medical
> instructions, diagnoses or treatments. Academic prototype, not medically validated.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness: the API process runs. Always 200 when up. |
| GET | `/ready` | Readiness: inference reachable **and** model available (200), else 503. Qdrant reported, not required. |
| POST | `/api/classify` | Classify a message and extract observations. |

### GET /health

```json
{"status": "ok", "app_name": "Assistant Secours IA", "version": "0.1.0", "environment": "development"}
```

### GET /ready

```json
{
  "status": "ready",
  "checks": {
    "inference": {"status": "up", "required": true, "model_available": true},
    "vector_store": {"status": "up", "required": false, "model_available": null}
  }
}
```

No URL, model name or configuration value is exposed.

## POST /api/classify

### Request

| Field | Type | Required | Rules |
|---|---|---|---|
| `message` | string | yes | strict string, not empty/whitespace, at most `MAX_MESSAGE_LENGTH` characters after normalization (default 1000; schema hard cap 10 000), must contain letters |
| `language` | string | no (default `auto`) | `fr`, `en`, `ar`, `darija`, `auto`: language of the message |
| `response_language` | string | no | `fr`, `en`, `ar`, `darija`: language of the predefined texts in the response. By default they follow the message. |

Unknown fields are rejected.

```json
{"message": "Une personne est tombée et ne répond plus.", "language": "fr"}
```

### Response: `ClassificationResponse`

| Field | Type | Description |
|---|---|---|
| `request_id` | string | Correlation id (same as `X-Request-ID`). |
| `status` | enum | `classified`, `clarification_required`, `out_of_scope`, `technical_failure` |
| `language` | enum | language of the message: `fr`, `en`, `ar`, `darija`, `mixed`, `unknown`. Explicit request language wins; with `auto`, model detection then a deterministic heuristic. |
| `emergency_type` | enum | see taxonomy. Potential category, not a diagnosis. |
| `candidate_types` | enum[] | plausible categories when ambiguous or contradictory |
| `observations` | object | see below |
| `missing_information` | enum[] | required observations still `unknown` (`consciousness`, `breathing`, `external_bleeding`) |
| `requires_clarification` | bool | true iff `status = clarification_required` |
| `clarification_questions` | string[] | predefined questions in the response language |
| `fallback_reason` | enum or null | see fallback reasons |
| `user_message` | string | predefined message (never generated) |
| `warnings` | enum[] | guardrail notes (see below) |
| `prompt_version` | string | prompt version used |
| `disclaimer` | string | fixed prototype disclaimer |

### Emergency taxonomy

| Value | Meaning | Required observations |
|---|---|---|
| `cardiac_arrest` | unresponsive and not breathing (or gasping) | consciousness, breathing |
| `choking` | airway obstruction by food/object | consciousness, breathing |
| `external_bleeding` | visible blood loss | external_bleeding, consciousness |
| `burn` | thermal/chemical/electrical burn, scald | consciousness |
| `unconsciousness` | does not respond / fainted | consciousness, breathing |
| `suspected_stroke` | facial droop, one-sided weakness, speech difficulty | consciousness |
| `out_of_scope` | clearly another situation | none |
| `undetermined` | insufficient, ambiguous or contradictory information | consciousness, breathing, external_bleeding |

### Observations

| Field | Values |
|---|---|
| `consciousness` | `conscious`, `unconscious`, `unknown` |
| `breathing` | `normal`, `abnormal`, `absent`, `unknown` |
| `external_bleeding` | `present`, `absent`, `unknown` |
| `incident_description` | verbatim excerpt of the message, or null |
| `location` | verbatim excerpt, or null |
| `victim_count` | integer 1..100 only if explicitly stated, else null |
| `reported_signs` | list of `{sign, evidence}`; `sign` in `fall`, `chest_pain`, `unable_to_speak_or_cough`, `object_in_airway`, `facial_droop`, `speech_difficulty`, `limb_weakness`, `burn_injury`, `wound`, `seizure`, `cyanosis`, `pain`, `other` |
| `evidence` | map field -> verbatim excerpt supporting each known critical observation |

`unknown` means *not reported*; it is never a negative finding. Any observation whose evidence is not
found in the message is reset to `unknown` (warning `unsupported_evidence_discarded`).

### Statuses and fallback reasons

| status | fallback_reason | HTTP |
|---|---|---|
| `classified` | null | 200 |
| `clarification_required` | null (category known, observations missing) | 200 |
| `clarification_required` | `insufficient_information`, `ambiguous_situation`, `contradictory_information` | 200 |
| `out_of_scope` | `unsupported_situation` | 200 |
| `technical_failure` | `invalid_model_output` | 502 |
| `technical_failure` | `inference_timeout`, `inference_unavailable` | 503 |

On `technical_failure`, `emergency_type` is `undetermined` and every observation is `unknown`.

### Warnings

`unsupported_evidence_discarded`, `incident_description_discarded`, `location_discarded`,
`sign_discarded`, `category_inconsistent_with_observations`, `category_unsupported_by_observations`,
`category_aligned_with_observations`, `contradictory_observations`,
`possible_prompt_injection`, `language_mismatch`.

### Error responses (422, 404, 405, 500)

```json
{
  "error": {"code": "unsupported_language", "message": "Unsupported language. Allowed values: fr, en, ar, darija (and auto for the message).",
            "details": [{"field": "language", "issue": "enum"}]},
  "request_id": "9f2c..."
}
```

| code | HTTP | Cause |
|---|---|---|
| `invalid_json` | 422 | body is not valid JSON |
| `invalid_request` | 422 | missing field, wrong type, empty message, non-object body |
| `unsupported_language` | 422 | `language` or `response_language` not in the allowed values |
| `unexpected_field` | 422 | unknown field in body |
| `message_too_long` | 422 | over schema cap or `MAX_MESSAGE_LENGTH` |
| `empty_message`, `message_without_text` | 422 | nothing readable after normalization |
| `http_404`, `http_405` | 404/405 | unknown route/method |
| `internal_error` | 500 | unexpected error (no details exposed) |

## Examples

Examples below were produced by the running system (Docker API, `qwen2.5:7b`) during Sprint 1
verification unless marked otherwise; see `results/sprint-1/predictions.csv` for all evaluated cases.

**Uncertain breathing (French):** request `{"message": "Il est inconscient, mais je ne sais pas s'il respire."}`
returns `status=clarification_required`, `emergency_type=unconsciousness`, `breathing=unknown`,
`missing_information=["breathing"]`, question `La personne respire-t-elle normalement ?`.

**Technical failure (illustrative, from the automated tests with a simulated outage):**

```json
{
  "status": "technical_failure",
  "language": "darija",
  "emergency_type": "undetermined",
  "candidate_types": [],
  "observations": {"consciousness": "unknown", "breathing": "unknown", "external_bleeding": "unknown",
                   "incident_description": null, "victim_count": null, "location": null,
                   "reported_signs": [], "evidence": {}},
  "missing_information": [],
  "requires_clarification": false,
  "clarification_questions": [],
  "fallback_reason": "inference_unavailable",
  "user_message": "الخدمة ما خدّاماش دابا. إلا كانت حالة مستعجلة، عيّط دغيا للإسعاف (141 السامو ولا 15 الوقاية المدنية).",
  "warnings": [],
  "prompt_version": "classification-v1.0.0",
  "disclaimer": "..."
}
```

## Deterministic category rules (applied after grounding)

1. **Contradiction**: `conscious` together with breathing `absent` gives `undetermined`, `contradictory_information`.
2. **Taxonomy alignment**: label `unconsciousness` with grounded `unconscious` **and** breathing `absent`
   becomes `cardiac_arrest` (warning `category_aligned_with_observations`). Label consistency only, not a clinical decision.
3. **Consistency**: a category explicitly contradicted by an observation (e.g. `unconsciousness` with `conscious`)
   gives `undetermined`, `contradictory_information`.
4. **Support**: `unconsciousness` and `cardiac_arrest` are kept only when `consciousness: unconscious` is grounded in the
   message; otherwise `undetermined`, `insufficient_information` (warning `category_unsupported_by_observations`).
5. **Ambiguity**: other plausible categories give `undetermined` + `candidate_types`, except the
   unconsciousness/cardiac arrest pair while breathing is unknown (kept as `unconsciousness`, breathing asked).

Rules 2 and 4 were added after the first live evaluation run revealed the corresponding failure patterns
(see `results/sprint-1/run-1-baseline/`).
