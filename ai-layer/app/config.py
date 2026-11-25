"""Settings read from .env. The backend base URL lives here, never in code."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    BACKEND_BASE_URL: str = "http://localhost:8000/api/v1"
    ANTHROPIC_API_KEY: str = ""
    LLM_MODEL: str = "claude-sonnet-5-5"
    MAX_TOOL_CALLS: int = 6
    DEFAULT_MAX_ROWS: int = 20
    REQUEST_TIMEOUT_SECONDS: float = 30
    CORS_ORIGINS: str = "http://localhost:5173"
    # Langfuse tracing. Off unless both keys are set (see app/observability.py).
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_BASE_URL: str = "https://cloud.langfuse.com"
    LANGFUSE_ENVIRONMENT: str = "development"
    # Local testing only: used when a request has no Authorization header (see app/main.py).
    DEV_BEARER_TOKEN: str = ""

    @property
    def base_url(self) -> str:
        return self.BACKEND_BASE_URL.rstrip("/")


settings = Settings()
