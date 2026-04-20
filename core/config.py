"""core/config.py — Settings via pydantic-settings. Load with Settings.load()."""
import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    environment: str = "development"

    # API
    anthropic_api_key: str = ""
    voyage_api_key: str = ""

    # Models
    primary_llm_model: str = "claude-sonnet-4-20250514"
    lightweight_llm_model: str = "claude-haiku-4-5-20251001"
    embedding_provider: str = "ollama"  # "ollama" | "voyage"
    ollama_host: str = "http://127.0.0.1:11434"  # Use IPv4 — httpx resolves localhost to ::1 which Ollama doesn't bind
    ollama_embedding_model: str = "nomic-embed-text:v1.5"
    embedding_dimensions: int = 768

    # Storage
    db_path: str = "./data/tikg.db"
    kuzu_path: str = "./data/kuzu_graph"
    raw_data_path: str = "./data/raw"
    processed_data_path: str = "./data/processed"
    obsidian_export_path: str = "./data/exports/obsidian"

    # Pipeline — Ollama is serial (one GPU context); keep concurrency low
    max_fragmentation_concurrency: int = 2
    max_metadata_concurrency: int = 2
    max_embedding_concurrency: int = 8
    max_relationship_concurrency: int = 2
    dedup_similarity_threshold: float = 0.92
    relationship_similarity_threshold: float = 0.75
    target_block_tokens: int = 3000
    max_block_tokens: int = 4000
    min_block_tokens: int = 500

    # Prompt versions
    fragmentation_prompt_version: str = "v1.0"
    metadata_prompt_version: str = "v1.0"
    relationship_prompt_version: str = "v1.0"
    synthesis_prompt_version: str = "v1.0"
    insight_prompt_version: str = "v1.0"

    # Feature flags
    enable_prompt_caching: bool = True
    enable_streaming: bool = True
    enable_relationship_detection: bool = True
    enable_obsidian_sync: bool = False

    # Retention
    log_retention_days: int = 365
    query_log_retention_days: int = 180

    @classmethod
    def load(cls) -> "Settings":
        env = os.getenv("TIKG_ENV", "development")
        env_file = f".env.{env}"
        if os.path.exists(env_file):
            return cls(_env_file=env_file)
        return cls()


# Singleton — import this everywhere
settings = Settings.load()
