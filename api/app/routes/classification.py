"""Classification endpoint (transport layer only)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.http import UTF8JSONResponse as JSONResponse
from app.dependencies import get_classification_service
from app.domain.emergencies.enums import ClassificationStatus, FallbackReason
from app.domain.emergencies.models import ClassificationOutcome
from app.nlp.service import ClassificationService
from app.schemas.requests import ClassificationRequest
from app.schemas.responses import ClassificationResponse, ErrorResponse

router = APIRouter(prefix="/api", tags=["classification"])


def http_status_for(outcome: ClassificationOutcome) -> int:
    if outcome.status is not ClassificationStatus.TECHNICAL_FAILURE:
        return 200
    if outcome.fallback_reason is FallbackReason.INVALID_MODEL_OUTPUT:
        return 502
    return 503


@router.post(
    "/classify",
    response_model=ClassificationResponse,
    responses={
        422: {"model": ErrorResponse, "description": "Invalid request"},
        502: {"model": ClassificationResponse, "description": "Invalid model output (safe fallback)"},
        503: {
            "model": ClassificationResponse,
            "description": "Inference unavailable or timed out (safe fallback)",
        },
    },
    summary="Classify a potential emergency and extract observations",
    description=(
        "Returns a potential emergency category (not a diagnosis), grounded observations and "
        "predefined clarification questions. Never returns medical instructions."
    ),
)
async def classify(
    payload: ClassificationRequest,
    request: Request,
    service: Annotated[ClassificationService, Depends(get_classification_service)],
) -> JSONResponse:
    outcome = await service.classify(payload.message, payload.language, payload.response_language)
    body = ClassificationResponse.from_outcome(outcome, request_id=request.state.request_id)
    return JSONResponse(status_code=http_status_for(outcome), content=body.model_dump(mode="json"))
