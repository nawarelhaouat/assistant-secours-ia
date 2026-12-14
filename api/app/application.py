"""Application factory and lifespan management."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.core.config import Environment, Settings, get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.http import UTF8JSONResponse
from app.core.logging import configure_logging
from app.inference.base import InferenceClient
from app.inference.ollama_client import OllamaClient
from app.nlp.classifier import LLMClassifier
from app.nlp.service import ClassificationService
from app.retrieval.qdrant_client import QdrantConnector
from app.routes import classification, health

DESCRIPTION = """
Sprint 1 backend of a secure, multilingual first aid assistant (academic prototype, Morocco).

* The LLM (local, via Ollama) only classifies the potential emergency and extracts observations.
* It never produces medical instructions; every response is built from validated application objects.
* **Not medically validated. Simulated data only.**
"""


def _wire(app: FastAPI, settings: Settings, inference: InferenceClient, qdrant: QdrantConnector) -> None:
    app.state.inference_client = inference
    app.state.qdrant = qdrant
    app.state.classification_service = ClassificationService(
        LLMClassifier(inference, settings.max_model_output_chars),
        settings.max_message_length,
    )


def create_app(
    settings: Settings | None = None,
    *,
    inference_client: InferenceClient | None = None,
    qdrant: QdrantConnector | None = None,
) -> FastAPI:
    """Build the FastAPI application.

    ``inference_client`` and ``qdrant`` can be injected (tests); otherwise they are
    created in the lifespan with a shared HTTPX client.
    """
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if inference_client is not None and qdrant is not None:
            yield
            return
        async with httpx.AsyncClient(limits=httpx.Limits(max_connections=20)) as http_client:
            _wire(
                app,
                settings,
                inference_client
                or OllamaClient(
                    http_client,
                    settings.ollama_url,
                    settings.ollama_model,
                    connect_timeout_s=settings.ollama_connect_timeout_s,
                    inference_timeout_s=settings.ollama_inference_timeout_s,
                    temperature=settings.ollama_temperature,
                    num_ctx=settings.ollama_num_ctx,
                    keep_alive=settings.ollama_keep_alive,
                ),
                qdrant or QdrantConnector(http_client, settings.qdrant_base_url, settings.qdrant_timeout_s),
            )
            yield

    docs_enabled = settings.app_env is not Environment.PRODUCTION
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        default_response_class=UTF8JSONResponse,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.settings = settings
    if inference_client is not None and qdrant is not None:
        _wire(app, settings, inference_client, qdrant)

    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.allowed_origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        request.state.request_id = uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(classification.router)
    return app
