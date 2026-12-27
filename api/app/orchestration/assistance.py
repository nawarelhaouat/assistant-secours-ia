"""Assistance pipeline (Sprint 2): classification, then validated protocol retrieval.

    START -> classify   ClassificationService (Sprint 1, unchanged)
          -> retrieve   only if the outcome is CLASSIFIED in a supported category:
                        ProtocolRetriever(message, category) -> procedure fiche + sources
          -> END        AssistanceOutcome

The protocol text is returned verbatim from the indexed reference documents.
The LLM never writes or rewrites it. Retrieval problems never break the
classification answer: the outcome then says ``protocol_status=unavailable``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.core.exceptions import InferenceError, VectorStoreError
from app.domain.emergencies.enums import (
    SUPPORTED_EMERGENCIES,
    ClassificationStatus,
    EmergencyType,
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


class AssistanceState(TypedDict, total=False):
    message: str
    language: RequestLanguage
    response_language: ResponseLanguage | None
    classification: ClassificationOutcome
    protocol_status: ProtocolStatus
    fiche: ProtocolFiche | None
    passages: tuple[Passage, ...]


async def fetch_protocol(
    retriever: ProtocolRetriever | None, query: str, category: EmergencyType
) -> tuple[ProtocolStatus, ProtocolFiche | None, tuple[Passage, ...]]:
    """Procedure fiche of ``category``. Retrieval problems are a status, never an exception."""
    if retriever is None:
        return ProtocolStatus.UNAVAILABLE, None, ()
    try:
        result = await retriever.retrieve(query, category.value)
    except (VectorStoreError, InferenceError) as exc:
        logger.warning("protocol_retrieval_failed", extra={"reason": exc.__class__.__name__})
        return ProtocolStatus.UNAVAILABLE, None, ()
    status = ProtocolStatus.NOT_FOUND if result.fiche is None else ProtocolStatus.FOUND
    return status, result.fiche, result.passages


class AssistanceService:
    """One message, one answer (stateless): a two-node LangGraph workflow."""

    def __init__(self, classification: ClassificationService, retriever: ProtocolRetriever | None) -> None:
        self._classification = classification
        self._retriever = retriever
        graph = StateGraph(AssistanceState)
        graph.add_node("classify", self._classify)
        graph.add_node("retrieve", self._retrieve)
        graph.add_edge(START, "classify")
        graph.add_conditional_edges("classify", self._after_classification, ["retrieve", END])
        graph.add_edge("retrieve", END)
        self.graph = graph.compile()

    async def _classify(self, state: AssistanceState) -> AssistanceState:
        outcome = await self._classification.classify(
            state["message"], state["language"], state["response_language"]
        )
        return {"classification": outcome}

    @staticmethod
    def _after_classification(state: AssistanceState) -> str:
        outcome = state["classification"]
        classified = outcome.status is ClassificationStatus.CLASSIFIED
        return "retrieve" if classified and outcome.emergency_type in SUPPORTED_EMERGENCIES else END

    async def _retrieve(self, state: AssistanceState) -> AssistanceState:
        status, fiche, passages = await fetch_protocol(
            self._retriever, state["message"], state["classification"].emergency_type
        )
        return {"protocol_status": status, "fiche": fiche, "passages": passages}

    async def assist(
        self,
        message: str,
        language: RequestLanguage,
        response_language: ResponseLanguage | None = None,
    ) -> AssistanceOutcome:
        state = await self.graph.ainvoke(
            {"message": message, "language": language, "response_language": response_language}
        )
        return AssistanceOutcome(
            state["classification"],
            state.get("protocol_status", ProtocolStatus.NOT_APPLICABLE),
            state.get("fiche"),
            state.get("passages", ()),
        )
