"""Assistance pipeline (Sprint 2): classification, then validated protocol retrieval.

    message -> ClassificationService (Sprint 1, unchanged)
            -> if the outcome is CLASSIFIED in a supported category:
                   ProtocolRetriever(message, category) -> procedure fiche + sources
            -> AssistanceOutcome

The protocol text is returned verbatim from the indexed reference documents.
The LLM never writes or rewrites it. Retrieval problems never break the
classification answer: the outcome then says ``protocol_status=unavailable``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum

from app.core.exceptions import InferenceError, VectorStoreError
from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    ClassificationStatus,
    RequestLanguage,
    ResponseLanguage,
)
from app.domain.emergencies.models import ClassificationOutcome
from app.nlp.service import ClassificationService
from app.retrieval.retriever import Passage, ProtocolFiche, ProtocolRetriever

logger = logging.getLogger(__name__)


class ProtocolStatus(StrEnum):
    FOUND = "found"
    NOT_APPLICABLE = "not_applicable"  # not classified (clarification, out of scope, failure)
    NOT_FOUND = "not_found"  # classified, but no procedure indexed for the category
    UNAVAILABLE = "unavailable"  # vector store or embedding model unreachable


@dataclass(frozen=True)
class AssistanceOutcome:
    classification: ClassificationOutcome
    protocol_status: ProtocolStatus
    fiche: ProtocolFiche | None = None
    passages: tuple[Passage, ...] = ()


class AssistanceService:
    def __init__(self, classification: ClassificationService, retriever: ProtocolRetriever | None) -> None:
        self._classification = classification
        self._retriever = retriever

    async def assist(
        self,
        message: str,
        language: RequestLanguage,
        response_language: ResponseLanguage | None = None,
    ) -> AssistanceOutcome:
        outcome = await self._classification.classify(message, language, response_language)
        if (
            outcome.status is not ClassificationStatus.CLASSIFIED
            or outcome.emergency_type not in SUPPORTED_EMERGENCIES
        ):
            return AssistanceOutcome(outcome, ProtocolStatus.NOT_APPLICABLE)
        if self._retriever is None:
            return AssistanceOutcome(outcome, ProtocolStatus.UNAVAILABLE)
        try:
            result = await self._retriever.retrieve(message, outcome.emergency_type.value)
        except (VectorStoreError, InferenceError) as exc:
            logger.warning("protocol_retrieval_failed", extra={"reason": exc.__class__.__name__})
            return AssistanceOutcome(outcome, ProtocolStatus.UNAVAILABLE)
        if result.fiche is None:
            return AssistanceOutcome(outcome, ProtocolStatus.NOT_FOUND, passages=result.passages)
        return AssistanceOutcome(outcome, ProtocolStatus.FOUND, result.fiche, result.passages)
