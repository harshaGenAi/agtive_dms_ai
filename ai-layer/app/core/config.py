"""Settings read from .env. The backend base URL lives here, never in code."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    BACKEND_BASE_URL: str = "http://localhost:8000/api/v1"
    # The chat model. Defaults to Qwen on OpenRouter (OpenAI-compatible API); all four are set in .env.
    LLM_PROVIDER: str = "openai"
    LLM_MODEL: str = "qwen/qwen3-max"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://openrouter.ai/api/v1"
    MAX_TOOL_CALLS: int = 6
    DEFAULT_MAX_ROWS: int = 100
    REQUEST_TIMEOUT_SECONDS: float = 30
    CORS_ORIGINS: str = "http://localhost:5173"
    # Langfuse tracing. Off unless both keys are set (see app/observability.py).
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_BASE_URL: str = "https://cloud.langfuse.com"
    LANGFUSE_ENVIRONMENT: str = "development"
    # Local testing only: used when a request has no Authorization header (see app/main.py).
    DEV_BEARER_TOKEN: str = ""
    # Chat bulk upload (see app/files.py).
    FILE_TTL_SECONDS: int = 1800
    MAX_FILES_PER_USER: int = 10  # a sheet, its ZIP, up to 4 PDFs, and the working copies of a multi-round session
    FALLBACK_UPLOAD_LIMIT_MB: int = 10
    MAX_READ_ROWS: int = 25
    MAX_EDITS_PER_PROPOSAL: int = 50
    # Offer the model only the tools that match the question (app/chat/tool_router.py): far fewer input tokens per call.
    # A question with no clear match still gets every tool.
    TOOL_ROUTING: bool = True
    TEMPLATE_CACHE_SECONDS: int = 3600
    # Chat sessions. Empty REDIS_URL keeps them in memory (lost on restart, not shared between workers).
    REDIS_URL: str = ""
    SESSION_TTL_SECONDS: int = 86400
    # Tool results are reused for this many seconds (per user; in Redis when REDIS_URL is set). 0 turns it off.
    TOOL_CACHE_SECONDS: int = 60
    # Usage (app/history/usage.py). Tokens one user may use per UTC day; 0 turns the quota off.
    DAILY_TOKEN_QUOTA_PER_USER: int = 0
    # Permanent chat history and audit log. Empty keeps nothing (see app/history/). postgresql://user:pass@host/db
    DATABASE_URL: str = ""
    # Apply pending migrations (ai-layer/migrations) when the service starts. Turn off if you run `alembic upgrade head`.
    DB_AUTO_MIGRATE: bool = True
    # Retention, in days; 0 keeps everything. Chats (with their messages and votes) are dropped when not touched for
    # HISTORY_RETENTION_DAYS; audit rows and usage events after LOG_RETENTION_DAYS. Checked every RETENTION_CHECK_HOURS.
    HISTORY_RETENTION_DAYS: int = 0
    LOG_RETENTION_DAYS: int = 0
    RETENTION_CHECK_HOURS: int = 6
    # Limits (app/core/limits.py). Requests per minute per user and per organisation; 0 turns a limit off.
    RATE_LIMIT_PER_USER_PER_MINUTE: int = 30
    RATE_LIMIT_PER_ORG_PER_MINUTE: int = 300
    # Concurrency caps, per process. 0 means no cap. A call waits at most GATE_WAIT_SECONDS for a slot.
    MAX_CONCURRENT_LLM_CALLS: int = 8
    MAX_CONCURRENT_BACKEND_CALLS: int = 24
    MAX_CONCURRENT_BACKEND_CALLS_PER_USER: int = 4
    GATE_WAIT_SECONDS: float = 20
    # The user context (menu and profile) is reused per token for this many seconds. 0 turns it off.
    TOKEN_CONTEXT_CACHE_SECONDS: int = 120
    # An Idempotency-Key replays the first answer for this long (app/core/idempotency.py).
    IDEMPOTENCY_TTL_SECONDS: int = 86400

    @property
    def base_url(self) -> str:
        return self.BACKEND_BASE_URL.rstrip("/")


settings = Settings()
