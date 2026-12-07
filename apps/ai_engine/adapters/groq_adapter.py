"""Groq adapter encapsulating all groq SDK calls."""

from django.conf import settings
from apps.ai_engine.adapters.base import AIProviderError, BaseAIAdapter


class GroqAdapter(BaseAIAdapter):
    provider_name = "groq"

    def generate_json(self, prompt: str, model: str, timeout: int) -> str:
        api_key = getattr(settings, "GROQ_API_KEY", "").strip()
        if not api_key:
            raise AIProviderError(
                "missing_key",
                "Groq API key is not configured on the server. Set GROQ_API_KEY in .env or choose Gemini.",
            )

        try:
            from groq import Groq
        except ImportError as exc:
            raise AIProviderError(
                "provider_unavailable",
                "Groq SDK is not installed on the server.",
            ) from exc

        try:
            client = Groq(api_key=api_key, timeout=float(max(5, int(timeout))))
            completion = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a strict career document analyst. Return valid JSON only matching the requested schema.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            choices = getattr(completion, "choices", None) or []
            text = choices[0].message.content if choices and choices[0].message else ""
            if not text or not text.strip():
                raise AIProviderError("invalid_json", "Groq returned an empty response.")
            return text
        except AIProviderError:
            raise
        except TimeoutError as exc:
            raise AIProviderError("timeout", "Groq request timed out. Please try again.") from exc
        except Exception as exc:
            msg = str(exc).lower()
            if "429" in msg or "rate" in msg or "limit" in msg:
                raise AIProviderError("rate_limit", "Groq rate limit reached. Please wait and retry.") from exc
            if "401" in msg or "403" in msg or "invalid api key" in msg or "authentication" in msg:
                raise AIProviderError("auth_error", "Groq authentication failed. Check server GROQ_API_KEY.") from exc
            if "404" in msg or "model_not_found" in msg or "does not exist" in msg:
                raise AIProviderError("invalid_model", f"Selected Groq model '{model}' is unavailable.") from exc
            if "timeout" in msg or "timed out" in msg:
                raise AIProviderError("timeout", "Groq request timed out. Please try again.") from exc
            if "connection" in msg or "network" in msg:
                raise AIProviderError("network_error", "Could not reach Groq API due to a network error.") from exc
            raise AIProviderError("provider_error", "Groq could not complete the request right now.") from exc
