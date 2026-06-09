"""Central configuration. All env vars, keys, URLs, and model names live here.

Loaded once via `get_settings()`. Uses pydantic for type coercion and validation,
so a misconfigured environment fails loudly at startup instead of mid-request.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Directory of this file, used to resolve data/vector-store paths independent of CWD.
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Validated application settings, populated from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM / provider -----------------------------------------------------
    # Either provider works. OpenRouter is preferred for chat when set; otherwise
    # OpenAI handles chat too. Embeddings + voice always use OpenAI.
    openrouter_api_key: str = Field(default="", description="OpenRouter key (chat only, optional).")
    openai_api_key: str = Field(default="", description="OpenAI key: chat fallback, embeddings, voice.")
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openai_base_url: str = "https://api.openai.com/v1"
    chat_model: str = "gpt-4o-mini"  # plain name; 'openai/' prefix added for OpenRouter
    embedding_model: str = "text-embedding-3-small"
    temperature: float = 0.3

    # --- Voice --------------------------------------------------------------
    whisper_model: str = "whisper-1"
    tts_model: str = "tts-1"
    tts_voice: str = "alloy"

    # --- RAG ----------------------------------------------------------------
    data_dir: Path = PROJECT_DIR / "data"
    chroma_dir: Path = BACKEND_DIR / "chroma_db"
    collection_name: str = "amsterdam_advisor"
    chunk_size: int = 800
    chunk_overlap: int = 150
    retrieval_k: int = 4

    # --- Memory -------------------------------------------------------------
    # When set, conversation memory persists in Postgres (survives restarts and
    # works across processes). When empty, falls back to in-process MemorySaver.
    database_url: str = Field(default="", description="postgresql://user:pass@host:port/db")

    # --- Resilience ---------------------------------------------------------
    request_timeout: float = 30.0  # seconds per LLM/embedding call
    max_retries: int = 3

    # --- API ----------------------------------------------------------------
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000"]
    max_upload_mb: int = 20

    @field_validator("temperature")
    @classmethod
    def _temp_range(cls, v: float) -> float:
        if not 0.0 <= v <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0")
        return v

    @model_validator(mode="after")
    def _require_a_chat_provider(self) -> "Settings":
        if not (self.openrouter_api_key or self.openai_api_key):
            raise ValueError("Set OPENROUTER_API_KEY or OPENAI_API_KEY (at least one).")
        return self

    @property
    def use_openrouter(self) -> bool:
        """Prefer OpenRouter for chat when its key is present."""
        return bool(self.openrouter_api_key)

    @property
    def chat_api_key(self) -> str:
        return self.openrouter_api_key if self.use_openrouter else self.openai_api_key

    @property
    def chat_base_url(self) -> str:
        return self.openrouter_base_url if self.use_openrouter else self.openai_base_url

    @property
    def chat_model_resolved(self) -> str:
        """OpenRouter namespaces models ('openai/gpt-4o-mini'); OpenAI does not."""
        return f"openai/{self.chat_model}" if self.use_openrouter else self.chat_model

    @field_validator("retrieval_k", "chunk_size", "chunk_overlap", "max_retries")
    @classmethod
    def _positive(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("must be a positive integer")
        return v

    @property
    def voice_enabled(self) -> bool:
        """Voice features require an OpenAI key (OpenRouter has no audio endpoints)."""
        return bool(self.openai_api_key)


@lru_cache
def get_settings() -> Settings:
    """Return the singleton Settings instance (cached so .env is read once)."""
    return Settings()
