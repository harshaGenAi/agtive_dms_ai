"""Creates the chat model. One place to change the provider, model or output limit."""
from __future__ import annotations

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from .config import settings

MAX_OUTPUT_TOKENS = 1500


def create_llm(model: str | None = None,
                api_key: str | None = None,
                max_tokens: int = MAX_OUTPUT_TOKENS,
                provider: str = "anthropic") -> BaseChatModel:
    """Build a chat model from parameters. Defaults come from the settings (.env)."""
    return init_chat_model(
        model or settings.LLM_MODEL,
        model_provider=provider,
        api_key=api_key or settings.ANTHROPIC_API_KEY,
        max_tokens=max_tokens,
    )
