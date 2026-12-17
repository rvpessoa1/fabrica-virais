"""Contrato comum para clientes LLM locais (Ollama) e em nuvem (Gemini API)."""

from __future__ import annotations

import re
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Erro genérico ao consultar ou validar resposta estruturada de um LLM."""


class JsonLLMClient(Protocol):
    """Interface mínima compartilhada pelos agentes do pipeline."""

    model: str

    def check_health(self) -> None:
        """Valida credenciais ou conectividade antes de iniciar o pipeline."""

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        temperature: float = 0.4,
        num_predict: int = 1800,
    ) -> T:
        """Gera saída JSON estruturada e validada contra o schema Pydantic."""


def strip_code_fences(raw_text: str) -> str:
    """Remove blocos ```json ... ``` se o modelo incluí-los na resposta."""
    cleaned = raw_text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL)
    return match.group(1).strip() if match else cleaned
