"""Cliente leve para modelos locais via API HTTP do Ollama."""

from __future__ import annotations

import json
from typing import TypeVar

import requests
from pydantic import BaseModel, ValidationError

from src.config import DEFAULT_OLLAMA_MODEL, OLLAMA_BASE_URL
from src.llm.base import LLMError, strip_code_fences

T = TypeVar("T", bound=BaseModel)


class OllamaError(LLMError):
    """Erro ao consultar ou validar resposta do servidor Ollama local."""


class OllamaClient:
    """Wrapper síncrono para chat estruturado com modelos locais do Ollama."""

    def __init__(
        self,
        model: str = DEFAULT_OLLAMA_MODEL,
        base_url: str = OLLAMA_BASE_URL,
        timeout_sec: int = 360,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = timeout_sec

    def check_health(self) -> None:
        """Verifica se o servidor Ollama responde e se o modelo está disponível."""
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=5)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise OllamaError(
                f"Ollama não está acessível em {self.base_url}. "
                "Inicie com `ollama serve` e tente novamente."
            ) from exc

        models = [m.get("name", "") for m in resp.json().get("models", [])]
        if not any(m == self.model or m.startswith(f"{self.model}:") for m in models):
            raise OllamaError(
                f"Modelo '{self.model}' não encontrado no Ollama. "
                f"Execute `ollama pull {self.model}`."
            )

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        temperature: float = 0.4,
        num_predict: int = 1800,
    ) -> T:
        """Solicita JSON válido ao Ollama e valida contra um schema Pydantic."""
        last_error: Exception | None = None
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        for attempt in range(2):
            payload = {
                "model": self.model,
                "messages": messages,
                "format": schema.model_json_schema(),
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "repeat_penalty": 1.15,
                    "num_ctx": 3072,
                    "num_predict": num_predict,
                },
            }
            try:
                resp = requests.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                    timeout=self.timeout_sec,
                )
                resp.raise_for_status()
                content = resp.json()["message"]["content"]
                parsed = json.loads(strip_code_fences(content))
                return schema.model_validate(parsed)
            except (requests.RequestException, KeyError, json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                if attempt == 0:
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Sua resposta anterior falhou na validação JSON ({exc}). "
                                "Retorne APENAS um objeto JSON válido seguindo exatamente os campos pedidos."
                            ),
                        }
                    )

        raise OllamaError(f"Falha ao obter JSON válido do Ollama após 2 tentativas: {last_error}")
