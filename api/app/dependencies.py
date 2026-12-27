"""FastAPI dependency providers (objects are created once in the application factory/lifespan)."""

from __future__ import annotations

from fastapi import Request

from app.core.config import Settings
from app.inference.base import InferenceClient
from app.nlp.service import ClassificationService
from app.orchestration.assistance import AssistanceService
from app.orchestration.guidance import GuidanceService
from app.retrieval.qdrant_client import QdrantConnector
from app.speech.recognizer import SpeechRecognizer


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_classification_service(request: Request) -> ClassificationService:
    return request.app.state.classification_service


def get_inference_client(request: Request) -> InferenceClient:
    return request.app.state.inference_client


def get_qdrant(request: Request) -> QdrantConnector:
    return request.app.state.qdrant


def get_assistance_service(request: Request) -> AssistanceService:
    return request.app.state.assistance_service


def get_guidance_service(request: Request) -> GuidanceService:
    return request.app.state.guidance_service


def get_speech_recognizer(request: Request) -> SpeechRecognizer:
    return request.app.state.speech_recognizer
