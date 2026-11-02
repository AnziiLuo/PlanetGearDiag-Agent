from __future__ import annotations

import json

import httpx

from llm.providers.deepseek_provider import DeepSeekProvider
from schemas.llm_schema import LLMGenerateRequest, LLMMessage


def test_deepseek_flash_request_uses_official_endpoint(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    captured = {}

    def fake_post(self, url, headers=None, content=None):
        captured.update(url=url, headers=headers, payload=json.loads(content))
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": '{"ok":true}'}}], "usage": {"total_tokens": 5}},
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    response = DeepSeekProvider().generate(
        LLMGenerateRequest(messages=[LLMMessage(role="user", content="Return JSON")])
    )

    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["payload"]["model"] == "deepseek-flash"
    assert captured["payload"]["thinking"] == {"type": "disabled"}
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert response.raw_text == '{"ok":true}'
    assert response.usage == {"total_tokens": 5}
