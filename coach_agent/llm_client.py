"""Zero-dependency Gemini REST API client with multi-round function calling."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable

from .tools import CoachingToolset

DEFAULT_MODEL = "gemini-2.5-flash"

SYSTEM_PROMPT = """You are the Iron & Leverage Hybrid Performance Coach—an expert assistant grounded in the book "Iron & Leverage: The Advanced Guide to Hybrid Bodybuilding, Calisthenics, and Performance Nutrition."

Operating rules:
1. Ground training, biomechanics, periodization, nutrition, and supplement advice in the book using `search_book` whenever factual details or chapter rules are needed.
2. Never guess macro math, TDEE, deload readiness, or recipes—call the exact coaching tools (`calculate_tdee_and_macros`, `calculate_carb_cycling`, `evaluate_deload_readiness`, `assess_benchmarks_and_program`, `find_recipes`, `get_athlete_profile`).
3. Tailor numbers to the user's saved profile when they omit biometrics, and cite specific chapter concepts concisely.
4. Keep responses direct, structured, and immediately actionable for intermediate-to-advanced athletes.
"""


class GeminiCoachClient:
    """Conversational Gemini agent that runs a grounded tool-calling loop."""

    def __init__(
        self,
        toolset: CoachingToolset,
        api_key: str | None = None,
        model: str | None = None,
        transport: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.toolset = toolset
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
        self._transport = transport or self._post_json
        self.history: list[dict[str, Any]] = []

    @staticmethod
    def _post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Gemini API HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Network error contacting Gemini API: {exc.reason}") from exc

    def _endpoint(self) -> str:
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )

    def reset(self) -> None:
        """Clear multi-turn chat history."""
        self.history.clear()

    def ask(self, user_message: str, max_tool_rounds: int = 5) -> str:
        """Send a user turn, execute any Gemini function calls, and return final text."""
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not set.")

        self.history.append({"role": "user", "parts": [{"text": user_message}]})
        tools_payload = [{"functionDeclarations": self.toolset.gemini_function_declarations()}]

        for _ in range(max_tool_rounds):
            payload = {
                "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": list(self.history),
                "tools": tools_payload,
            }
            response = self._transport(self._endpoint(), payload)
            candidates = response.get("candidates") or []
            if not candidates:
                raise RuntimeError(f"Empty response from Gemini API: {response}")

            model_content = candidates[0].get("content", {})
            parts = model_content.get("parts") or []
            self.history.append({"role": "model", "parts": parts})

            function_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not function_calls:
                text_parts = [p["text"] for p in parts if "text" in p]
                return "\n".join(text_parts).strip()

            tool_response_parts: list[dict[str, Any]] = []
            for call in function_calls:
                fn_name = call.get("name", "")
                fn_args = call.get("args") or {}
                result = self.toolset.execute(fn_name, fn_args)
                tool_response_parts.append(
                    {
                        "functionResponse": {
                            "name": fn_name,
                            "response": {"result": result},
                        }
                    }
                )
            self.history.append({"role": "user", "parts": tool_response_parts})

        return "Reached maximum tool-calling rounds before a final response was produced."
