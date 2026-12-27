"""Modular LLM client abstraction supporting Gemini and OpenAI."""

import asyncio
import json
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class LLMClientError(Exception):
    """Base exception for LLM provider failures."""


class LLMRateLimitError(LLMClientError):
    """Raised when the LLM provider returns HTTP 429."""


class LLMTimeoutError(LLMClientError):
    """Raised when the LLM provider times out."""


class LLMInvalidResponseError(LLMClientError):
    """Raised when the LLM returns malformed or non-JSON output."""


class BaseLLMClient(ABC):
    """Abstract interface for LLM providers."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Send prompts to the LLM and return a parsed JSON dictionary."""


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON from raw LLM text, stripping markdown code fences if present."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMInvalidResponseError("LLM response was not valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise LLMInvalidResponseError("LLM JSON response must be an object.")
    return parsed


class GeminiLLMClient(BaseLLMClient):
    """Google Gemini REST API client."""

    provider_name = "gemini"

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self.model_name = settings.gemini_model
        self._external_client = http_client

    def _get_api_key(self) -> str:
        if not self._settings.gemini_api_key:
            raise LLMClientError("GEMINI_API_KEY is not configured.")
        return self._settings.gemini_api_key.get_secret_value().strip()

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        api_key = self._get_api_key()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }

        last_exc: Exception | None = None
        for attempt in range(self._settings.llm_max_retries + 1):
            try:
                if self._external_client is not None:
                    response = await self._external_client.post(url, json=payload, headers=headers)
                else:
                    async with httpx.AsyncClient(timeout=self._settings.llm_timeout_seconds) as client:
                        response = await client.post(url, json=payload, headers=headers)

                if response.status_code == 429:
                    raise LLMRateLimitError("Gemini API rate limit exceeded.")
                if response.status_code >= 500:
                    raise LLMClientError(f"Gemini upstream error (status {response.status_code}).")
                if response.status_code >= 400:
                    raise LLMClientError(f"Gemini request rejected (status {response.status_code}).")

                data = response.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    raise LLMInvalidResponseError("Gemini returned no candidates.")
                parts = (candidates[0].get("content") or {}).get("parts") or []
                if not parts or "text" not in parts[0]:
                    raise LLMInvalidResponseError("Gemini candidate missing text content.")
                return _extract_json_object(parts[0]["text"])
            except httpx.TimeoutException as exc:
                last_exc = LLMTimeoutError("Gemini API request timed out.")
                if attempt < self._settings.llm_max_retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                raise last_exc from exc
            except LLMRateLimitError:
                raise
            except LLMInvalidResponseError:
                raise
            except httpx.RequestError as exc:
                last_exc = LLMClientError(f"Gemini network error: {type(exc).__name__}")
                if attempt < self._settings.llm_max_retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                raise last_exc from exc

        raise last_exc or LLMClientError("Gemini request failed.")


class OpenAILLMClient(BaseLLMClient):
    """OpenAI Chat Completions REST API client."""

    provider_name = "openai"

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self.model_name = settings.openai_model
        self._external_client = http_client

    def _get_api_key(self) -> str:
        if not self._settings.openai_api_key:
            raise LLMClientError("OPENAI_API_KEY is not configured.")
        return self._settings.openai_api_key.get_secret_value().strip()

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        api_key = self._get_api_key()
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": self.model_name,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            if self._external_client is not None:
                response = await self._external_client.post(url, json=payload, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self._settings.llm_timeout_seconds) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("OpenAI API request timed out.") from exc
        except httpx.RequestError as exc:
            raise LLMClientError(f"OpenAI network error: {type(exc).__name__}") from exc

        if response.status_code == 429:
            raise LLMRateLimitError("OpenAI API rate limit exceeded.")
        if response.status_code >= 400:
            raise LLMClientError(f"OpenAI API error (status {response.status_code}).")

        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMInvalidResponseError("OpenAI returned no choices.")
        content = (choices[0].get("message") or {}).get("content")
        if not content:
            raise LLMInvalidResponseError("OpenAI message missing content.")
        return _extract_json_object(content)


def create_llm_client(
    settings: Settings,
    http_client: httpx.AsyncClient | None = None,
) -> BaseLLMClient | None:
    """Factory returning the configured LLM client, or None if unconfigured."""
    if not settings.has_llm_credentials:
        return None
    if settings.llm_provider == "gemini":
        return GeminiLLMClient(settings=settings, http_client=http_client)
    if settings.llm_provider == "openai":
        return OpenAILLMClient(settings=settings, http_client=http_client)
    return None
