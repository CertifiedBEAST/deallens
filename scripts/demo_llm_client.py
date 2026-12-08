"""Feature 1 demo: config + logging + async LLM client.

Asks 6 V&A questions two ways and compares the time:
  1. one after another (sequential)
  2. all at once with asyncio.gather (concurrent, max 5 in flight)

Run: uv run python scripts/demo_llm_client.py
"""

import asyncio
import time

from deallens.core.config import get_settings
from deallens.core.llm_client import LLMClient
from deallens.core.logging import setup_logging

QUESTIONS = [
    "What is EBITDA? One sentence.",
    "What is due diligence in an acquisition? One sentence.",
    "What is a term sheet? One sentence.",
    "What is a pitch deck? One sentence.",
    "What is ARR in SaaS companies? One sentence.",
    "What is a cap table? One sentence.",
]


def ask(question: str) -> list[dict]:
    return [
        {"role": "system", "content": "You are a concise M&A analyst."},
        {"role": "user", "content": question},
    ]


async def main() -> None:
    setup_logging()
    settings = get_settings()
    print("Settings loaded. Key is hidden:", settings.azure_openai_api_key)

    llm = LLMClient(settings)
    try:
        # 1. Sequential: each call waits for the previous one to finish.
        start = time.perf_counter()
        for q in QUESTIONS:
            await llm.chat(ask(q), max_tokens=60)
        sequential = time.perf_counter() - start

        # 2. Concurrent: start all calls, then wait for all of them together.
        start = time.perf_counter()
        results = await asyncio.gather(*(llm.chat(ask(q), max_tokens=60) for q in QUESTIONS))
        concurrent = time.perf_counter() - start

        print("\n--- Answers ---")
        for q, r in zip(QUESTIONS, results):
            print(f"Q: {q}\nA: {r.text}\n")

        tokens = sum(r.prompt_tokens + r.completion_tokens for r in results)
        print(f"Sequential: {sequential:.1f} s")
        print(f"Concurrent: {concurrent:.1f} s  ({sequential / concurrent:.1f}x faster)")
        print(f"Tokens used (concurrent run): {tokens}")

        vectors = await llm.embed(["revenue growth", "sales increase", "office furniture"])
        print(f"\nEmbedded 3 texts -> {len(vectors)} vectors of {len(vectors[0])} numbers each")
    finally:
        await llm.close()


if __name__ == "__main__":
    asyncio.run(main())
