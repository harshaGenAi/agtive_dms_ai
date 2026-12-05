"""Creates the chat model. One place to change the provider or model.

Everything is configured through .env (see config.py): LLM_PROVIDER, LLM_MODEL, LLM_API_KEY, LLM_BASE_URL.
The default is Qwen on OpenRouter, which speaks the OpenAI API.
"""
from __future__ import annotations

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from app.core.config import settings


def create_llm(model: str | None = None,
                api_key: str | None = None,
                provider: str | None = None,
                base_url: str | None = None) -> BaseChatModel:
    """Build a chat model from parameters. Defaults come from the settings (.env)."""
    kwargs = {}
    url = base_url or settings.LLM_BASE_URL
    if url:
        kwargs["base_url"] = url
    return init_chat_model(
        model or settings.LLM_MODEL,
        model_provider=provider or settings.LLM_PROVIDER,
        api_key=api_key or settings.LLM_API_KEY,
        **kwargs,
    )
