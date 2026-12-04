"""Smoke test: checks that every Azure service DealLens depends on is reachable.

Run: uv run python tests/smoke_test.py
Never prints keys or connection strings, only results and error messages.
"""

import os
import sys

from dotenv import load_dotenv

load_dotenv()


def env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is missing in .env")
    return value


def openai_client():
    from openai import AzureOpenAI

    return AzureOpenAI(
        azure_endpoint=env("AZURE_OPENAI_ENDPOINT"),
        api_key=env("AZURE_OPENAI_API_KEY"),
        api_version=env("AZURE_OPENAI_API_VERSION"),
    )


def check_openai_chat() -> str:
    r = openai_client().chat.completions.create(
        model=env("AZURE_OPENAI_CHAT_DEPLOYMENT"),
        messages=[{"role": "user", "content": "Reply with just: OK"}],
        max_tokens=5,
    )
    return f"reply={r.choices[0].message.content!r}, tokens={r.usage.total_tokens}"


def check_openai_embeddings() -> str:
    r = openai_client().embeddings.create(
        model=env("AZURE_OPENAI_EMBED_DEPLOYMENT"),
        input="DealLens smoke test",
    )
    return f"vector dimensions={len(r.data[0].embedding)}"


def check_blob_storage() -> str:
    from azure.storage.blob import BlobServiceClient

    svc = BlobServiceClient.from_connection_string(env("STORAGE_CONNECTION_STRING"))
    names = [c.name for c in svc.list_containers()]
    return f"containers={names}"


def check_ai_search() -> str:
    from azure.core.credentials import AzureKeyCredential
    from azure.search.documents.indexes import SearchIndexClient

    client = SearchIndexClient(env("AZURE_SEARCH_ENDPOINT"), AzureKeyCredential(env("AZURE_SEARCH_KEY")))
    names = list(client.list_index_names())
    return f"indexes={names}"


def check_cosmos() -> str:
    from azure.cosmos import CosmosClient

    client = CosmosClient(env("COSMOS_ENDPOINT"), credential=env("COSMOS_KEY"))
    db = client.get_database_client(env("COSMOS_DATABASE"))
    names = [c["id"] for c in db.list_containers()]
    return f"database={db.id}, containers={names}"


CHECKS = [
    ("OpenAI chat", check_openai_chat),
    ("OpenAI embeddings", check_openai_embeddings),
    ("Blob Storage", check_blob_storage),
    ("AI Search", check_ai_search),
    ("Cosmos DB", check_cosmos),
]


def main() -> int:
    # Windows consoles default to cp1252, which can't print the emoji below.
    sys.stdout.reconfigure(encoding="utf-8")
    failures = 0
    for name, check in CHECKS:
        try:
            print(f"✅ {name:<18} {check()}")
        except Exception as e:  # report every failure, keep checking the rest
            failures += 1
            first_line = str(e).strip().splitlines()[0] if str(e).strip() else ""
            print(f"❌ {name:<18} {type(e).__name__}: {first_line}")
    print(f"\n{len(CHECKS) - failures}/{len(CHECKS)} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
