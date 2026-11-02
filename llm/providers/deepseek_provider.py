from __future__ import annotations

import json
import os

import httpx

from llm.base import LLMProvider
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


class DeepSeekProvider(LLMProvider):
    """OpenAI-compatible DeepSeek chat completions."""

    name = "deepseek"

    def __init__(self, model: str = "deepseek-flash") -> None:
        self.model = os.getenv("DEEPSEEK_MODEL", model)
        self.api_key = os.getenv("DEEPSEEK_API_KEY", "")
        self.base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        if not self.api_key:
            raise ValueError("DEEPSEEK_API_KEY is not set")
        payload = {
            "model": self.model,
            "messages": [{"role": msg.role, "content": msg.content} for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "thinking": {"type": "disabled"},
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                content=json.dumps(payload),
            )
        resp.raise_for_status()
        data = resp.json()
        raw_text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return LLMGenerateResponse(raw_text=raw_text, usage=usage)
