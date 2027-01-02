from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "FabCopilot"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+asyncpg://fabcopilot:fabcopilot@localhost:5432/fabcopilot"
    )
    redis_url: str = "redis://localhost:6379/0"
    cache_backend: str = "memory"  # memory | redis（Redis 不可用时自动回退内存）
    cache_ttl_seconds: int = 300
    cache_max_size: int = 512

    rate_limit_enabled: bool = False
    rate_limit_requests: int = 120
    rate_limit_window_seconds: int = 60

    # 链路追踪：本地 span JSONL 始终记录；配置 OTLP 端点后可上报 Phoenix/Langfuse
    tracing_enabled: bool = True
    otlp_traces_endpoint: str | None = None
    otlp_traces_headers: str | None = None  # JSON，例如 {"Authorization": "Basic ..."}

    llm_provider: str = "mock"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b-instruct"
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    llm_timeout_seconds: float = 60.0

    embedding_model: str = "BAAI/bge-small-zh-v1.5"
    embedding_provider: str = "hash"
    embedding_dim: int = 256
    reranker_model: str = "BAAI/bge-reranker-base"
    reranker_provider: str = "lexical"

    data_dir: str = "data"
    index_dir: str = "data/index"
    chunk_size: int = 700
    chunk_overlap: int = 100
    retrieval_top_k: int = 8
    rerank_top_k: int = 5
    min_evidence_score: float = 0.23

    cors_origins: str = "http://localhost:8501,http://127.0.0.1:8501"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
