"""Application factory and lifespan management."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.core.config import Environment, LLMProvider, Settings, get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.http import UTF8JSONResponse
from app.core.logging import configure_logging
from app.domain.protocols.library import get_library
from app.inference.base import InferenceClient
from app.inference.fallback_client import FallbackClient, OnlineClient
from app.inference.groq_client import GroqClient
from app.inference.ollama_client import OllamaClient
from app.nlp.answers import AnswerReader
from app.nlp.classifier import LLMClassifier
from app.nlp.responder import ReplyWriter
from app.nlp.service import ClassificationService
from app.nlp.talk import Talker
from app.nlp.understanding import MessageReader
from app.orchestration.assistance import AssistanceService
from app.orchestration.guidance import GuidanceService
from app.orchestration.sessions import SessionStore
from app.retrieval.embeddings import OllamaEmbedder
from app.retrieval.qdrant_client import QdrantConnector
from app.retrieval.retriever import ProtocolRetriever
from app.routes import assistance, classification, guidance, health, transcription
from app.speech.recognizer import SpeechRecognizer, WhisperRecognizer

DESCRIPTION = """
Sprint 1 backend of a secure, multilingual first aid assistant (academic prototype, Morocco).

* The LLM (local via Ollama, or Groq if configured) only classifies the potential emergency
  and extracts observations.
* It never produces medical instructions; every response is built from validated application objects.
* **Not medically validated. Simulated data only.**
"""


def _wire(
    app: FastAPI,
    settings: Settings,
    inference: InferenceClient,
    qdrant: QdrantConnector,
    retriever: ProtocolRetriever | None,
) -> None:
    app.state.inference_client = inference
    # Rewording is allowed per model: when the local one replaces Groq, it does not reword.
    online = inference.online if isinstance(inference, FallbackClient) else None
    app.state.qdrant = qdrant
    app.state.classification_service = ClassificationService(
        LLMClassifier(inference, settings.max_model_output_chars),
        settings.max_message_length,
    )
    app.state.assistance_service = AssistanceService(app.state.classification_service, retriever)
    app.state.guidance_service = GuidanceService(
        app.state.classification_service,
        retriever,
        get_library(),
        SessionStore(settings.session_ttl_minutes * 60, settings.max_sessions),
        reader=AnswerReader(inference),
        messages=MessageReader(inference, settings.max_model_output_chars),
        writer=ReplyWriter(
            online or inference,
            settings.max_model_output_chars,
            settings.reply_languages,
            available=(lambda: online.available) if online else None,
        ),
        talker=Talker(
            inference,
            lambda: (
                settings.groq_talk_languages
                if (online.available if online else settings.llm_provider is LLMProvider.GROQ)
                else settings.ollama_talk_languages
            ),
            timeout_s=settings.talk_timeout_s,
            fast=(lambda: online.available) if online else None,
        ),
        max_message_length=settings.max_message_length,
        retrieval_timeout_s=settings.guidance_retrieval_timeout_s,
    )


def _engines(settings: Settings, http_client: httpx.AsyncClient) -> InferenceClient:
    """The configured engine, with the local one behind Groq."""
    engine = _inference_client(settings, http_client)
    if settings.llm_provider is not LLMProvider.GROQ or not settings.groq_fallback:
        return engine
    local = settings.model_copy(update={"llm_provider": LLMProvider.OLLAMA})
    return FallbackClient(OnlineClient(engine), _inference_client(local, http_client))


def _inference_client(settings: Settings, http_client: httpx.AsyncClient) -> InferenceClient:
    """One engine only: the evaluations must know which model they measure."""
    if settings.llm_provider is LLMProvider.GROQ:
        return GroqClient(
            http_client,
            str(settings.groq_base_url),
            settings.groq_api_key.get_secret_value().strip(),
            settings.groq_model,
            connect_timeout_s=settings.ollama_connect_timeout_s,
            inference_timeout_s=settings.groq_inference_timeout_s,
            temperature=settings.ollama_temperature,
            reasoning_effort=settings.groq_reasoning_effort.strip(),
        )
    return OllamaClient(
        http_client,
        settings.ollama_url,
        settings.ollama_model,
        connect_timeout_s=settings.ollama_connect_timeout_s,
        inference_timeout_s=settings.ollama_inference_timeout_s,
        temperature=settings.ollama_temperature,
        num_ctx=settings.ollama_num_ctx,
        keep_alive=settings.ollama_keep_alive,
    )


def create_app(
    settings: Settings | None = None,
    *,
    inference_client: InferenceClient | None = None,
    qdrant: QdrantConnector | None = None,
    retriever: ProtocolRetriever | None = None,
    speech_recognizer: SpeechRecognizer | None = None,
) -> FastAPI:
    """Build the FastAPI application.

    ``inference_client``, ``qdrant`` and ``retriever`` can be injected (tests);
    otherwise they are created in the lifespan with a shared HTTPX client. When
    the two first are injected without a retriever, protocols are "unavailable".
    ``speech_recognizer`` defaults to Whisper, loaded at the first recording.
    """
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if inference_client is not None and qdrant is not None:
            yield
            return
        async with httpx.AsyncClient(limits=httpx.Limits(max_connections=20)) as http_client:
            vector_store = qdrant or QdrantConnector(
                http_client, settings.qdrant_base_url, settings.qdrant_timeout_s
            )
            embedder = OllamaEmbedder(
                http_client,
                settings.ollama_url,
                settings.embedding_model,
                dimension=settings.embedding_dimension,
                batch_size=settings.embedding_batch_size,
                timeout_s=settings.embedding_timeout_s,
                connect_timeout_s=settings.ollama_connect_timeout_s,
                keep_alive=settings.ollama_keep_alive,
            )
            _wire(
                app,
                settings,
                inference_client or _engines(settings, http_client),
                vector_store,
                retriever or ProtocolRetriever(embedder, vector_store, settings.qdrant_collection),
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
    app.state.speech_recognizer = speech_recognizer or WhisperRecognizer(
        settings.speech_model_dir, settings.speech_num_threads
    )
    if inference_client is not None and qdrant is not None:
        _wire(app, settings, inference_client, qdrant, retriever)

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
    app.include_router(assistance.router)
    app.include_router(guidance.router)
    app.include_router(transcription.router)
    return app
