from typing import Any, Dict, Optional

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.core.exceptions import ExternalServiceError


class GeminiGateway:
    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.GEMINI_MODEL
        self._client: Optional[genai.Client] = None

    def _get_client(self) -> genai.Client:
        if not self.api_key or self.api_key.startswith("YOUR_"):
            raise ExternalServiceError(
                "GEMINI_API_KEY is not configured in the backend environment.",
                status_code=503,
            )
        if self._client is None:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate_structured_json(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: Dict[str, Any],
    ) -> tuple[Dict[str, Any], Dict[str, int]]:
        import json

        client = self._get_client()
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    response_schema=response_schema,
                ),
            )
        except Exception as exc:
            raise ExternalServiceError(f"Gemini API call failed: {exc}") from exc

        usage = _extract_token_usage(response)
        raw_text = (response.text or "{}").strip()
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ExternalServiceError("Gemini returned invalid JSON payload.") from exc
        return parsed, usage

    def get_raw_client(self) -> genai.Client:
        return self._get_client()


def _extract_token_usage(response: Any) -> Dict[str, int]:
    meta = getattr(response, "usage_metadata", None)
    if not meta:
        return {"prompt_tokens": 0, "candidates_tokens": 0, "total_tokens": 0}
    return {
        "prompt_tokens": int(getattr(meta, "prompt_token_count", 0) or 0),
        "candidates_tokens": int(getattr(meta, "candidates_token_count", 0) or 0),
        "total_tokens": int(getattr(meta, "total_token_count", 0) or 0),
    }
