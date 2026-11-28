from functools import lru_cache
from typing import Any

from langchain.chat_models import init_chat_model

from backend.app.config import settings
from backend.app.store import store


@lru_cache(maxsize=32)
def _create_chat_model(selected_provider: str, selected_model: str, ollama_url: str):
    options: dict[str, object] = {"model": selected_model, "model_provider": selected_provider}
    if selected_provider == "ollama":
        options["base_url"] = ollama_url
    elif selected_provider in {"openai", "openai-compatible"}:
        options["api_key"] = settings.openai_api_key or "not-configured"
        if settings.openai_base_url:
            options["base_url"] = settings.openai_base_url
        if selected_provider == "openai-compatible":
            options["model_provider"] = "openai"
    elif selected_provider == "google-genai":
        if not settings.google_api_key:
            raise ValueError("Set GOOGLE_API_KEY to use Gemini through the Google AI API.")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=selected_model, api_key=settings.google_api_key)
    else:
        raise ValueError(f"Unsupported model provider: {selected_provider}")
    return init_chat_model(**options)


def get_chat_model(provider: str | None = None, model: str | None = None):
    configured = store.get("configuration", "llm") or {}
    selected_provider = provider or configured.get("provider") or settings.provider
    selected_model = model or configured.get("model") or settings.model
    ollama_url = configured.get("ollama_base_url") or settings.ollama_base_url
    return _create_chat_model(selected_provider, selected_model, ollama_url)


def response_text(response: Any) -> str:
    """Normalize LangChain text across providers that return content blocks."""
    text_value = getattr(response, "text", None)
    if isinstance(text_value, str) and text_value.strip():
        return text_value
    content = getattr(response, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        if parts:
            return "\n".join(parts)
    return str(content)


def estimate_cost_usd(input_tokens: int, output_tokens: int, input_rate: float | None, output_rate: float | None) -> float | None:
    """Estimate USD cost using explicitly configured per-million-token rates."""
    if input_rate is None or output_rate is None:
        return None
    return (max(0, input_tokens) * input_rate + max(0, output_tokens) * output_rate) / 1_000_000


async def ainvoke_with_fallback(messages: list[Any], provider: str | None = None, model: str | None = None):
    configured = store.get("configuration", "llm") or {}
    primary_provider = provider or configured.get("provider") or settings.provider
    primary_model = model or configured.get("model") or settings.model
    try:
        return await get_chat_model(primary_provider, primary_model).ainvoke(messages)
    except Exception:
        fallback_provider = configured.get("fallback_provider")
        fallback_model = configured.get("fallback_model")
        if not fallback_provider or not fallback_model or (fallback_provider == primary_provider and fallback_model == primary_model):
            raise
        return await get_chat_model(fallback_provider, fallback_model).ainvoke(messages)


def model_status() -> dict[str, object]:
    configured = store.get("configuration", "llm") or {}
    provider = configured.get("provider", settings.provider)
    model = configured.get("model", settings.model)
    fallback_provider = configured.get("fallback_provider")
    fallback_model = configured.get("fallback_model")
    input_cost = configured.get("input_cost_usd_per_million")
    output_cost = configured.get("output_cost_usd_per_million")
    if input_cost is None:
        input_cost = settings.llm_input_cost_usd_per_million
    if output_cost is None:
        output_cost = settings.llm_output_cost_usd_per_million
    ollama_base_url = configured.get("ollama_base_url") or settings.ollama_base_url
    configured_by_provider = {
        "ollama": True,
        "openai": bool(settings.openai_api_key),
        "openai-compatible": bool(settings.openai_api_key),
        "google-genai": bool(settings.google_api_key),
    }
    is_configured = configured_by_provider.get(provider, False)
    return {
        "provider": provider,
        "model": model,
        "fallback_provider": fallback_provider,
        "fallback_model": fallback_model,
        "input_cost_usd_per_million": input_cost,
        "output_cost_usd_per_million": output_cost,
        "cost_tracking": "estimated from operator-configured per-million-token rates" if input_cost is not None and output_cost is not None else "token counts only; configure both per-million-token rates to estimate cost",
        "ollama_base_url": ollama_base_url,
        "configured": is_configured,
        "mode": "mock" if settings.mock_mode else "live",
        "note": "The endpoint/model is not considered live until a successful request is made.",
    }
