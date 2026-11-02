from __future__ import annotations

import json
import os

import httpx

from llm.base import LLMProvider
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


class AnthropicProvider(LLMProvider):
    """Minimal placeholder for the standard Anthropic Messages API.

    Claude Code CLI integration belongs to ``ClaudePrintProvider``.  This
    provider intentionally contains no gateway impersonation, settings.json
    fallback, extended-thinking extraction, native tool-use adaptation or
    custom retry policy.  It mirrors the small OpenAI provider and remains only
    as a conventional API extension point.
    """

    name = "anthropic"

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        self.model = os.getenv("ANTHROPIC_MODEL", model)
        self.api_key = os.getenv("ANTHROPIC_API_KEY", "")
        self.base_url = os.getenv(
            "ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1"
        ).rstrip("/")
        self.api_version = os.getenv("ANTHROPIC_VERSION", "2023-06-01")
        self.timeout_sec = float(os.getenv("ANTHROPIC_TIMEOUT_SEC", "30"))

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY is not set")

        system_text = "\n\n".join(
            msg.content
            for msg in request.messages
            if (msg.role or "").lower() == "system" and msg.content
        )
        messages = [
            {
                "role": "assistant" if (msg.role or "").lower() == "assistant" else "user",
                "content": msg.content,
            }
            for msg in request.messages
            if (msg.role or "").lower() != "system"
        ]
        payload: dict[str, object] = {
            "model": self.model,
            "messages": messages or [{"role": "user", "content": ""}],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if system_text:
            payload["system"] = system_text

        with httpx.Client(timeout=self.timeout_sec) as client:
            response = client.post(
                f"{self.base_url}/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": self.api_version,
                    "content-type": "application/json",
                },
                content=json.dumps(payload),
            )
        response.raise_for_status()
        data = response.json()
        raw_text = "".join(
            str(block.get("text") or "")
            for block in data.get("content", [])
            if isinstance(block, dict) and block.get("type") == "text"
        ).strip()
        return LLMGenerateResponse(raw_text=raw_text, usage=data.get("usage", {}) or {})
