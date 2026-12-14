"""Liveness and readiness probes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app import __version__
from app.core.config import Settings
from app.core.http import UTF8JSONResponse as JSONResponse
from app.dependencies import get_inference_client, get_qdrant, get_settings_dep
from app.inference.base import InferenceClient
from app.retrieval.qdrant_client import QdrantConnector
from app.schemas.responses import DependencyCheck, HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness: the API process is running")
async def health(settings: Annotated[Settings, Depends(get_settings_dep)]) -> HealthResponse:
    return HealthResponse(app_name=settings.app_name, version=__version__, environment=settings.app_env.value)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
    summary="Readiness: dependencies required for classification are available",
)
async def ready(
    inference: Annotated[InferenceClient, Depends(get_inference_client)],
    qdrant: Annotated[QdrantConnector, Depends(get_qdrant)],
) -> JSONResponse:
    inference_health = await inference.check_health()
    qdrant_up = await qdrant.is_ready()
    inference_ok = inference_health.reachable and inference_health.model_available
    body = ReadinessResponse(
        # Qdrant is reported but not required: classification does not use it in Sprint 1.
        status="ready" if inference_ok else "not_ready",
        checks={
            "inference": DependencyCheck(
                status="up" if inference_health.reachable else "down",
                required=True,
                model_available=inference_health.model_available,
            ),
            "vector_store": DependencyCheck(status="up" if qdrant_up else "down", required=False),
        },
    )
    return JSONResponse(status_code=200 if inference_ok else 503, content=body.model_dump(mode="json"))
