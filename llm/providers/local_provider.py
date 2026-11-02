from __future__ import annotations

import json
import os

import httpx

from llm.base import LLMProvider
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


class LocalProvider(LLMProvider):
    """OpenAI-compatible local LLM endpoint (e.g., vLLM, LM Studio, Ollama compat layer)."""

    name = "local"

    def __init__(self, model: str = "local-model") -> None:
        self.model = os.getenv("LOCAL_LLM_MODEL", model)
        self.base_url = os.getenv("LOCAL_LLM_BASE_URL", "http://127.0.0.1:11434/v1")
        self.api_key = os.getenv("LOCAL_LLM_API_KEY", "local")

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        if not self.base_url:
            raise ValueError("LOCAL_LLM_BASE_URL is not set")
        payload = {
            "model": self.model,
            "messages": [{"role": msg.role, "content": msg.content} for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{self.base_url.rstrip('/')}/chat/completions",
                headers=headers,
                content=json.dumps(payload),
            )
        resp.raise_for_status()
        data = resp.json()
        raw_text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return LLMGenerateResponse(raw_text=raw_text, usage=usage)
