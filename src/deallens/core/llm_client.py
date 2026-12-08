"""One async client for every Azure OpenAI call DealLens makes.

Why a wrapper instead of calling the SDK directly everywhere:
- Concurrency limit (semaphore) lives in one place, so 1000 documents can't
  fire 1000 requests at once and hit 429 rate limits.
- Retries with backoff are configured once (the SDK retries 429/5xx for us).
- Token usage and latency are logged for every call: that is how we will
  track cost and prove latency improvements later.
- The rest of the code depends on LLMClient, not on the SDK, so tests can
  swap in a fake client (dependency injection, Phase 5).
"""

import asyncio
import logging
import time
from dataclasses import dataclass

from openai import AsyncAzureOpenAI

from deallens.core.config import Settings

log = logging.getLogger(__name__)


@dataclass
class ChatResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = AsyncAzureOpenAI(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key.get_secret_value(),
            api_version=settings.azure_openai_api_version,
            max_retries=5,  # exponential backoff on 429 / 5xx, built into the SDK
            timeout=60,
        )
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_llm_calls)

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> ChatResult:
        async with self._semaphore:  # wait here if too many calls are in flight
            start = time.perf_counter()
            response = await self._client.chat.completions.create(
                model=self._settings.azure_openai_chat_deployment,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            latency_ms = (time.perf_counter() - start) * 1000

        usage = response.usage
        log.info(
            "chat done: %d prompt + %d completion tokens, %.0f ms",
            usage.prompt_tokens,
            usage.completion_tokens,
            latency_ms,
        )
        return ChatResult(
            text=response.choices[0].message.content or "",
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            latency_ms=latency_ms,
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Turn texts into vectors. One request handles a whole batch of texts."""
        async with self._semaphore:
            start = time.perf_counter()
            response = await self._client.embeddings.create(
                model=self._settings.azure_openai_embed_deployment,
                input=texts,
            )
            latency_ms = (time.perf_counter() - start) * 1000

        log.info(
            "embed done: %d texts, %d tokens, %.0f ms",
            len(texts),
            response.usage.total_tokens,
            latency_ms,
        )
        return [item.embedding for item in response.data]

    async def close(self) -> None:
        await self._client.close()
