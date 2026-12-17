"""Cliente em nuvem usando a Gemini API oficial (`google-genai`, Interactions API)."""

from __future__ import annotations

import json
import os
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from src.config import DEFAULT_GEMINI_MODEL
from src.llm.base import LLMError, strip_code_fences

T = TypeVar("T", bound=BaseModel)

_FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-4-hydrogen")


class GeminiError(LLMError):
    """Erro ao consultar ou validar resposta estruturada da Gemini API."""


def _is_transient_error(exc: Exception) -> bool:
    """Identifica picos temporários (503/429/404/timeout) que justificam fallback rápido."""
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in ("503", "429", "404", "not_found", "service_unavailable", "high demand", "rate", "quota", "timeout")
    )


class GeminiClient:
    """Wrapper síncrono compatível para saídas JSON estruturadas no Free/Paid Tier do Gemini."""

    def __init__(
        self,
        model: str = DEFAULT_GEMINI_MODEL,
        api_key: str | None = None,
        timeout_sec: int = 35,
    ) -> None:
        self.model = model
        self._active_model = model
        self.api_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
        self.timeout_sec = timeout_sec
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.api_key:
            raise GeminiError(
                "Variável `GEMINI_API_KEY` não configurada. "
                "Gere uma chave gratuita em https://aistudio.google.com/apikey."
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise GeminiError(
                "SDK `google-genai` não instalado. Execute `pip install \"google-genai>=3.5.0\"`."
            ) from exc

        self._client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=int(self.timeout_sec * 1000)),
        )
        return self._client

    def check_health(self) -> None:
        """Verifica se o SDK e a `GEMINI_API_KEY` estão configurados."""
        self._get_client()

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        temperature: float = 0.4,
        num_predict: int = 1800,
    ) -> T:
        """Solicita JSON estrito ao Gemini (Interactions API) com fallback rápido automático."""
        del temperature  # Interactions API usa `max_output_tokens` na geração padrão atual
        client = self._get_client()
        candidates = [self._active_model, *(m for m in _FALLBACK_MODELS if m != self._active_model)]
        last_error: Exception | None = None

        for candidate_model in candidates:
            prompt_text = user_prompt
            for attempt in range(2):
                try:
                    interaction = client.interactions.create(
                        model=candidate_model,
                        input=prompt_text,
                        system_instruction=system_prompt,
                        generation_config={"max_output_tokens": max(1024, num_predict)},
                        response_format={
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": schema.model_json_schema(),
                        },
                        store=False,
                        timeout=float(self.timeout_sec),
                    )
                    raw_text = getattr(interaction, "output_text", None) or ""
                    parsed = json.loads(strip_code_fences(raw_text))
                    result = schema.model_validate(parsed)
                    self._active_model = candidate_model
                    return result
                except (json.JSONDecodeError, ValidationError) as exc:
                    last_error = exc
                    if attempt == 0:
                        prompt_text = (
                            f"{user_prompt}\n\n"
                            f"ATENÇÃO: sua tentativa anterior falhou na validação JSON ({exc}). "
                            "Retorne APENAS um JSON válido compatível com todos os campos do schema."
                        )
                except Exception as exc:
                    last_error = exc
                    if _is_transient_error(exc):
                        time.sleep(1.0)
                        break
                    raise GeminiError(
                        f"Falha ao obter JSON válido do Gemini ({candidate_model}): {last_error}"
                    ) from exc

        raise GeminiError(f"Falha ao obter JSON válido do Gemini após fallbacks: {last_error}")
