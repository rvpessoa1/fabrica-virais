"""Fábrica de clientes LLM para alternar entre execução local (Ollama) e nuvem (Gemini)."""

from __future__ import annotations

import os
from typing import Literal

from src.config import DEFAULT_GEMINI_MODEL, DEFAULT_OLLAMA_MODEL
from src.llm.base import JsonLLMClient, LLMError
from src.llm.gemini_client import GeminiClient, GeminiError
from src.llm.ollama_client import OllamaClient, OllamaError

LLMProvider = Literal["auto", "ollama", "gemini"]


def create_llm_client(
    provider: LLMProvider = "auto",
    model: str | None = None,
) -> JsonLLMClient:
    """Seleciona Gemini na nuvem quando `GEMINI_API_KEY` existe ou usa Ollama local."""
    use_gemini = provider == "gemini" or (
        provider == "auto" and bool(os.getenv("GEMINI_API_KEY", "").strip())
    )
    if use_gemini:
        return GeminiClient(model=model or DEFAULT_GEMINI_MODEL)
    return OllamaClient(model=model or DEFAULT_OLLAMA_MODEL)


__all__ = [
    "GeminiClient",
    "GeminiError",
    "JsonLLMClient",
    "LLMError",
    "LLMProvider",
    "OllamaClient",
    "OllamaError",
    "create_llm_client",
]
