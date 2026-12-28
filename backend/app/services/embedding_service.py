"""Embedding generation service with Gemini/OpenAI support and deterministic local fallback."""

import hashlib
import math
import re

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


class EmbeddingService:
    """Generates fixed-dimension embeddings with graceful fallback."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._external_client = http_client

    @property
    def dimension(self) -> int:
        return self._settings.rag_embedding_dim

    def local_hash_embedding(self, text: str) -> list[float]:
        """Deterministic L2-normalized feature-hashing embedding (offline/fallback)."""
        dim = self.dimension
        vec = [0.0] * dim
        tokens = _TOKEN_RE.findall((text or "").lower())
        if not tokens:
            vec[0] = 1.0
            return vec

        # Unigrams + bigrams for better semantic overlap on error names & phrases
        features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "big") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    async def _embed_gemini(self, text: str) -> tuple[list[float], str]:
        assert self._settings.gemini_api_key is not None
        api_key = self._settings.gemini_api_key.get_secret_value().strip()
        model = self._settings.gemini_embedding_model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:embedContent"
        )
        payload = {
            "model": f"models/{model}",
            "content": {"parts": [{"text": text[:8000]}]},
            "outputDimensionality": self.dimension,
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }

        if self._external_client is not None:
            response = await self._external_client.post(url, json=payload, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=self._settings.llm_timeout_seconds) as client:
                response = await client.post(url, json=payload, headers=headers)

        if response.status_code >= 400:
            raise RuntimeError(f"Gemini embedding error (status {response.status_code})")

        data = response.json()
        values = (data.get("embedding") or {}).get("values")
        if not isinstance(values, list) or len(values) != self.dimension:
            raise RuntimeError("Gemini embedding returned unexpected vector dimensions.")
        return [float(x) for x in values], model

    async def _embed_openai(self, text: str) -> tuple[list[float], str]:
        assert self._settings.openai_api_key is not None
        api_key = self._settings.openai_api_key.get_secret_value().strip()
        model = self._settings.openai_embedding_model
        url = "https://api.openai.com/v1/embeddings"
        payload = {
            "model": model,
            "input": text[:8000],
            "dimensions": self.dimension,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        if self._external_client is not None:
            response = await self._external_client.post(url, json=payload, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=self._settings.llm_timeout_seconds) as client:
                response = await client.post(url, json=payload, headers=headers)

        if response.status_code >= 400:
            raise RuntimeError(f"OpenAI embedding error (status {response.status_code})")

        data = response.json()
        items = data.get("data") or []
        if not items or not isinstance(items[0].get("embedding"), list):
            raise RuntimeError("OpenAI embedding response missing vector.")
        values = items[0]["embedding"]
        if len(values) != self.dimension:
            raise RuntimeError("OpenAI embedding returned unexpected vector dimensions.")
        return [float(x) for x in values], model

    async def embed_text(self, text: str) -> tuple[list[float], str]:
        """Return (embedding_vector, model_name), falling back to local hashing on error."""
        if self._settings.has_llm_credentials:
            try:
                if self._settings.llm_provider == "gemini":
                    return await self._embed_gemini(text)
                if self._settings.llm_provider == "openai":
                    return await self._embed_openai(text)
            except Exception as exc:
                logger.warning(
                    "Embedding provider failed (%s); falling back to local-hash-%s: %s",
                    type(exc).__name__,
                    self.dimension,
                    exc,
                )

        return self.local_hash_embedding(text), f"local-hash-{self.dimension}"
