"""Base adapter contract and safe internal error classification."""


class AIProviderError(Exception):
    """Safe domain error raised by AI provider adapters (never leaks secrets/traces)."""

    def __init__(self, category: str, user_message: str):
        super().__init__(user_message)
        self.category = category
        self.user_message = user_message


class BaseAIAdapter:
    """Common interface implemented by Gemini and Groq adapters."""

    provider_name: str = ""

    def generate_json(self, prompt: str, model: str, timeout: int) -> str:
        raise NotImplementedError
