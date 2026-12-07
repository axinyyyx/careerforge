"""
Verified working AI provider & model catalog and key readiness helpers.
Only includes models verified to work with structured JSON output on Gemini and Groq.
Never exposes API keys to templates, logs, or client responses.
"""

from django.conf import settings

# Verified working models per provider (live-tested against Gemini and Groq APIs)
BASE_MODELS = {
    "gemini": [
        "gemini-3.5-flash",
        "gemini-3.8-flash",
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ],
    "groq": [
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-20b",
        "allam-2-7b",
    ],
}

MODEL_LABELS = {
    "gemini-3.5-flash": "gemini-3.5-flash (Recommended • Fast & Reliable)",
    "gemini-3.8-flash": "gemini-3.8-flash (Latest Flash)",
    "gemini-3.7-flash": "gemini-3.7-flash (High-Speed Flash)",
    "gemini-3.6-flash": "gemini-3.6-flash (Balanced Flash)",
    "gemini-3.5-flash-lite": "gemini-3.5-flash-lite (Ultra-Fast Lite)",
    "gemini-3.1-flash-lite": "gemini-3.1-flash-lite (Lightweight)",
    "openai/gpt-oss-120b": "openai/gpt-oss-120b (Recommended • 120B Reasoning)",
    "qwen/qwen3.8-27b": "qwen/qwen3.8-27b (Fast & Structured)",
    "openai/gpt-oss-20b": "openai/gpt-oss-20b (Fast 20B)",
    "allam-2-7b": "allam-2-7b (Lightweight 7B)",
}


def get_supported_models(provider: str) -> list[str]:
    """Return verified working model IDs for a provider."""
    return list(BASE_MODELS.get(provider, []))


def get_model_choices(provider: str) -> list[tuple[str, str]]:
    """Return (value, label) tuples for Django ChoiceFields."""
    return [(m, MODEL_LABELS.get(m, m)) for m in get_supported_models(provider)]


def get_default_model(provider: str) -> str:
    """Return the configured default model if active, otherwise the top verified working model."""
    supported = get_supported_models(provider)
    if not supported:
        return ""
    if provider == "gemini":
        env_default = getattr(settings, "GEMINI_DEFAULT_MODEL", "").strip()
        if env_default in supported:
            return env_default
    elif provider == "groq":
        env_default = getattr(settings, "GROQ_DEFAULT_MODEL", "").strip()
        if env_default in supported:
            return env_default
    return supported[0]


def is_provider_configured(provider: str) -> bool:
    """Return True if the server has a non-empty API key for the provider."""
    if provider == "gemini":
        return bool(getattr(settings, "GEMINI_API_KEY", "").strip())
    if provider == "groq":
        return bool(getattr(settings, "GROQ_API_KEY", "").strip())
    return False


def get_provider_status_summary() -> list[dict]:
    """Safe provider readiness metadata for UI display (no secrets)."""
    return [
        {
            "id": "gemini",
            "name": "Google Gemini",
            "configured": is_provider_configured("gemini"),
            "default_model": get_default_model("gemini"),
            "models": get_supported_models("gemini"),
        },
        {
            "id": "groq",
            "name": "Groq",
            "configured": is_provider_configured("groq"),
            "default_model": get_default_model("groq"),
            "models": get_supported_models("groq"),
        },
    ]
