"""Google Gemini adapter encapsulating all google-genai SDK calls."""

from django.conf import settings
from apps.ai_engine.adapters.base import AIProviderError, BaseAIAdapter


class GeminiAdapter(BaseAIAdapter):
    provider_name = "gemini"

    def generate_json(self, prompt: str, model: str, timeout: int) -> str:
        api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
        if not api_key:
            raise AIProviderError(
                "missing_key",
                "Gemini API key is not configured on the server. Set GEMINI_API_KEY in .env or choose Groq.",
            )

        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise AIProviderError(
                "provider_unavailable",
                "Google GenAI SDK is not installed on the server.",
            ) from exc

        try:
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=max(5, int(timeout)) * 1000),
            )
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            text = getattr(response, "text", None) or ""
            if not text.strip():
                raise AIProviderError("invalid_json", "Gemini returned an empty response.")
            return text
        except AIProviderError:
            raise
        except TimeoutError as exc:
            raise AIProviderError("timeout", "Gemini request timed out. Please try again.") from exc
        except Exception as exc:
            msg = str(exc).lower()
            if "429" in msg or "quota" in msg or "rate" in msg or "resource_exhausted" in msg:
                raise AIProviderError("rate_limit", "Gemini rate limit or quota reached. Please wait and retry.") from exc
            if "401" in msg or "403" in msg or "api key" in msg or "permission" in msg or "unauthenticated" in msg:
                raise AIProviderError("auth_error", "Gemini authentication failed. Check server GEMINI_API_KEY.") from exc
            if "404" in msg or "not found" in msg or "model" in msg and "unsupported" in msg:
                raise AIProviderError("invalid_model", f"Selected Gemini model '{model}' was not accepted.") from exc
            if "timeout" in msg or "timed out" in msg:
                raise AIProviderError("timeout", "Gemini request timed out. Please try again.") from exc
            if "connection" in msg or "network" in msg or "dns" in msg or "ssl" in msg:
                raise AIProviderError("network_error", "Could not reach Gemini API due to a network error.") from exc
            raise AIProviderError("provider_error", "Gemini could not complete the request right now.") from exc
