"""LLM-backed classifier: prompt construction + inference + strict output parsing."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.emergencies.enums import RequestLanguage
from app.guardrails.output_validation import parse_model_output
from app.inference.base import InferenceClient
from app.nlp.prompts import build_classification_messages
from app.schemas.llm_output import ModelClassificationOutput, model_output_json_schema


@dataclass(frozen=True)
class ClassifierResult:
    output: ModelClassificationOutput
    latency_ms: float
    model: str


class LLMClassifier:
    """Calls the inference engine and returns a schema-valid (but still unverified) result.

    Raises inference errors or ``InvalidModelOutputError``; never returns raw text.
    """

    def __init__(self, inference: InferenceClient, max_output_chars: int) -> None:
        self._inference = inference
        self._max_output_chars = max_output_chars
        self._schema = model_output_json_schema()

    async def analyze(self, message: str, language_hint: RequestLanguage) -> ClassifierResult:
        messages = build_classification_messages(message, language_hint)
        result = await self._inference.generate_structured(messages, self._schema)
        output = parse_model_output(result.content, self._max_output_chars)
        return ClassifierResult(output=output, latency_ms=result.latency_ms, model=result.model)
