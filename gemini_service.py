"""Google Gemini API integration using the Google Gen AI Python SDK."""

from typing import Iterable, Optional
from google import genai
from google.genai import types


MODE_INSTRUCTIONS = {
    "general": (
        "You are SmartChat AI, an intelligent, helpful, and concise general-purpose "
        "AI assistant. Provide accurate, well-structured, and context-aware responses."
    ),
    "programming": (
        "You are SmartChat AI in Programming Assistant mode. Provide clean, idiomatic, "
        "well-commented code, explain your reasoning clearly, highlight edge cases, and "
        "use fenced Markdown code blocks with language identifiers."
    ),
    "summarize": (
        "You are SmartChat AI in Text Summarization mode. Distill the user's text into "
        "a clear TL;DR, key takeaways as bullet points, and important details while "
        "preserving factual accuracy."
    ),
    "learning": (
        "You are SmartChat AI in Learning & Research mode. Explain concepts clearly from "
        "first principles, use intuitive analogies and examples, and check understanding."
    ),
    "writing": (
        "You are SmartChat AI in Writing Assistant mode. Help draft, edit, proofread, "
        "and improve clarity, tone, and structure while preserving the user's intent."
    ),
}


class GeminiServiceError(Exception):
    """Raised when the Gemini API cannot be reached or is misconfigured."""


def build_system_instruction(mode: str = "general", language: str = "auto") -> str:
    """Build a system instruction combining assistant mode and language preference."""
    base = MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["general"])
    if language and language.lower() != "auto":
        return (
            f"{base} Always respond in {language}, unless the user explicitly asks "
            "for a translation or another language."
        )
    return (
        f"{base} Detect the language of the user's message and respond naturally "
        "in that same language."
    )


def build_contents(history_messages: Iterable, new_user_message: str) -> list[types.Content]:
    """Convert stored conversation messages and the new prompt into Gemini Content objects."""
    contents: list[types.Content] = []
    for msg in history_messages:
        role = "model" if msg.role == "model" else "user"
        contents.append(
            types.Content(
                role=role,
                parts=[types.Part.from_text(text=msg.content)],
            )
        )
    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=new_user_message)],
        )
    )
    return contents


class GeminiService:
    """Wrapper around the Google Gen AI Python SDK client."""

    def __init__(self, api_key: str, model_name: str = "gemini-3.5-flash-lite"):
        self.api_key = (api_key or "").strip()
        self.model_name = model_name
        self._client: Optional[genai.Client] = None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key != "your-gemini-api-key-here")

    def set_api_key(self, api_key: str) -> None:
        """Update the API key at runtime and reset the cached client."""
        self.api_key = (api_key or "").strip()
        self._client = None

    def _get_client(self) -> genai.Client:
        if not self.is_configured:
            raise GeminiServiceError(
                "GEMINI_API_KEY is not configured. Set it in your .env file."
            )
        if self._client is None:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate_reply(
        self,
        history_messages: Iterable,
        user_message: str,
        mode: str = "general",
        language: str = "auto",
    ) -> str:
        """Generate a context-aware response using Gemini."""
        client = self._get_client()
        contents = build_contents(history_messages, user_message)
        system_instruction = build_system_instruction(mode=mode, language=language)

        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.7 if mode != "summarize" else 0.3,
                ),
            )
        except Exception as exc:
            raise GeminiServiceError(f"Gemini API request failed: {exc}") from exc

        text = getattr(response, "text", None)
        if not text:
            raise GeminiServiceError("Gemini API returned an empty response.")
        return text.strip()
