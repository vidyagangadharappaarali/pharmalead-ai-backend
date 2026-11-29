import json
from typing import Any, Dict, List, Optional

from google.genai import types
from sqlalchemy.orm import Session

from app.ai.gemini.client import GeminiGateway, _extract_token_usage
from app.ai.gemini.prompts import COPILOT_SYSTEM_PROMPT
from app.ai.gemini.tools import execute_authorized_tool, get_copilot_tool_declarations
from app.core.exceptions import ExternalServiceError
from app.models.user import User

COPILOT_RESPONSE_SCHEMA: Dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "answer": {"type": "STRING"},
        "verified_facts": {"type": "ARRAY", "items": {"type": "STRING"}},
        "recommendations": {"type": "ARRAY", "items": {"type": "STRING"}},
        "missing_information": {"type": "ARRAY", "items": {"type": "STRING"}},
        "requires_human_approval": {"type": "BOOLEAN"},
    },
    "required": [
        "answer",
        "verified_facts",
        "recommendations",
        "missing_information",
        "requires_human_approval",
    ],
}


class SalesCopilotService:
    def __init__(self, gateway: Optional[GeminiGateway] = None) -> None:
        self.gateway = gateway or GeminiGateway()

    def chat(
        self,
        *,
        db: Session,
        user: User,
        message: str,
        lead_id: Optional[int] = None,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        client = self.gateway.get_raw_client()
        tools = get_copilot_tool_declarations()
        tools_invoked: List[str] = []
        total_usage = {"prompt_tokens": 0, "candidates_tokens": 0, "total_tokens": 0}

        contents: List[types.Content] = []
        for turn in (history or [])[-6:]:
            role = "user" if turn.get("role") == "user" else "model"
            contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=turn.get("content", ""))])
            )

        user_prompt = message if lead_id is None else f"[Context lead_id={lead_id}] {message}"
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)]))

        # Phase 1: Function-calling resolution loop (controlled backend tools only)
        for _ in range(4):
            try:
                resp = client.models.generate_content(
                    model=self.gateway.model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=COPILOT_SYSTEM_PROMPT,
                        tools=tools,
                    ),
                )
            except Exception as exc:
                raise ExternalServiceError(f"Gemini Copilot call failed: {exc}") from exc

            usage = _extract_token_usage(resp)
            for k in total_usage:
                total_usage[k] += usage.get(k, 0)

            function_calls = getattr(resp, "function_calls", None) or []
            if not function_calls:
                break

            candidate_content = resp.candidates[0].content
            contents.append(candidate_content)
            tool_parts: List[types.Part] = []
            for fc in function_calls:
                tools_invoked.append(fc.name)
                result = execute_authorized_tool(db, user, fc.name, dict(fc.args or {}))
                tool_parts.append(
                    types.Part.from_function_response(name=fc.name, response={"result": result})
                )
            contents.append(types.Content(role="user", parts=tool_parts))

        # Phase 2: Enforce structured JSON final output separating facts vs recommendations
        try:
            final_resp = client.models.generate_content(
                model=self.gateway.model,
                contents=contents
                + [
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_text(
                                text="Synthesize your final response strictly as the requested JSON object."
                            )
                        ],
                    )
                ],
                config=types.GenerateContentConfig(
                    system_instruction=COPILOT_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=COPILOT_RESPONSE_SCHEMA,
                ),
            )
        except Exception as exc:
            raise ExternalServiceError(f"Gemini Copilot synthesis failed: {exc}") from exc

        usage = _extract_token_usage(final_resp)
        for k in total_usage:
            total_usage[k] += usage.get(k, 0)

        try:
            parsed = json.loads((final_resp.text or "{}").strip())
        except json.JSONDecodeError as exc:
            raise ExternalServiceError("Copilot returned malformed JSON output.") from exc

        parsed["tools_invoked"] = list(dict.fromkeys(tools_invoked))
        parsed["token_usage"] = total_usage
        parsed["requires_human_approval"] = True
        return parsed
