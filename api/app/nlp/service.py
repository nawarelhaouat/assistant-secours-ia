"""Classification pipeline orchestration (plain async steps, LangGraph-ready).

message -> input guardrails -> LLM classifier -> strict output validation
        -> evidence grounding -> deterministic rules -> controlled outcome / fallback
"""

from __future__ import annotations

import logging
import time

from app.core.exceptions import (
    InferenceResponseError,
    InferenceTimeoutError,
    InferenceUnavailableError,
    InvalidModelOutputError,
)
from app.core.logging import message_fingerprint
from app.domain.emergencies import rules
from app.domain.emergencies.enums import (
    FallbackReason,
    RequestLanguage,
    ResponseLanguage,
    ValidationWarning,
)
from app.domain.emergencies.models import ClassificationOutcome
from app.guardrails.fallback import outcome_from_decision, technical_failure_outcome
from app.guardrails.input_validation import prepare_input
from app.nlp.classifier import LLMClassifier
from app.nlp.extraction import ground_observations
from app.nlp.language import detect_language, resolve_language, script_conflicts
from app.nlp.prompts import PROMPT_VERSION

logger = logging.getLogger(__name__)


class ClassificationService:
    def __init__(self, classifier: LLMClassifier, max_message_length: int) -> None:
        self._classifier = classifier
        self._max_message_length = max_message_length

    async def classify(
        self,
        message: str,
        language: RequestLanguage,
        response_language: ResponseLanguage | None = None,
    ) -> ClassificationOutcome:
        """``response_language`` sets the language of the predefined texts (default: that of the message)."""
        prepared = prepare_input(message, self._max_message_length)
        heuristic = detect_language(prepared.text)
        warnings: list[ValidationWarning] = []
        if prepared.possible_injection:
            warnings.append(ValidationWarning.POSSIBLE_PROMPT_INJECTION)
        if script_conflicts(language, heuristic):
            warnings.append(ValidationWarning.LANGUAGE_MISMATCH)

        started = time.perf_counter()
        fingerprint = message_fingerprint(prepared.text)
        try:
            result = await self._classifier.analyze(prepared.text, language)
        except InferenceTimeoutError:
            return self._failure(
                FallbackReason.INFERENCE_TIMEOUT,
                language,
                response_language,
                heuristic,
                warnings,
                fingerprint,
            )
        except (InferenceUnavailableError, InferenceResponseError):
            return self._failure(
                FallbackReason.INFERENCE_UNAVAILABLE,
                language,
                response_language,
                heuristic,
                warnings,
                fingerprint,
            )
        except InvalidModelOutputError as exc:
            logger.warning("invalid_model_output", extra={"msg_id": fingerprint, "reason": str(exc)})
            return self._failure(
                FallbackReason.INVALID_MODEL_OUTPUT,
                language,
                response_language,
                heuristic,
                warnings,
                fingerprint,
            )

        observations, grounding_warnings = ground_observations(result.output, prepared.text)
        decision = rules.decide(
            result.output.emergency_type, list(result.output.candidate_types), observations
        )
        resolved = resolve_language(language, result.output.language, heuristic)
        outcome = outcome_from_decision(
            decision,
            observations,
            resolved,
            PROMPT_VERSION,
            extra_warnings=(*warnings, *grounding_warnings),
            response_language=response_language,
        )
        logger.info(
            "classification_completed",
            extra={
                "msg_id": fingerprint,
                "msg_len": len(prepared.text),
                "status": outcome.status.value,
                "emergency_type": outcome.emergency_type.value,
                "model_emergency_type": result.output.emergency_type.value,
                "inference_ms": round(result.latency_ms),
                "total_ms": round((time.perf_counter() - started) * 1000),
                "warnings": [w.value for w in outcome.warnings],
            },
        )
        return outcome

    def _failure(
        self,
        reason: FallbackReason,
        requested: RequestLanguage,
        response_language: ResponseLanguage | None,
        heuristic,
        warnings: list[ValidationWarning],
        fingerprint: str,
    ) -> ClassificationOutcome:
        logger.warning("classification_fallback", extra={"msg_id": fingerprint, "reason": reason.value})
        return technical_failure_outcome(
            reason,
            resolve_language(requested, None, heuristic),
            PROMPT_VERSION,
            tuple(warnings),
            response_language=response_language,
        )
