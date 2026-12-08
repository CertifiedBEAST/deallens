"""App settings, loaded once from environment variables / the .env file.

Why a Settings class instead of os.environ["..."] everywhere:
- One place lists every setting the app needs.
- Pydantic validates on startup: a missing value fails immediately with a clear
  message, not deep inside a pipeline run.
- SecretStr hides keys when printed or logged (shows '**********').
"""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Azure OpenAI
    azure_openai_endpoint: str
    azure_openai_api_key: SecretStr
    azure_openai_api_version: str
    azure_openai_chat_deployment: str = "chat"
    azure_openai_embed_deployment: str = "embed"

    # Azure AI Search
    azure_search_endpoint: str
    azure_search_key: SecretStr
    azure_search_index: str = "deallens-chunks"

    # Cosmos DB
    cosmos_endpoint: str
    cosmos_key: SecretStr
    cosmos_database: str = "deallens"

    # Blob Storage
    storage_connection_string: SecretStr

    # Tuning
    max_concurrent_llm_calls: int = 5


@lru_cache
def get_settings() -> Settings:
    """Build Settings once and reuse it (reading .env on every call is wasteful)."""
    return Settings()
