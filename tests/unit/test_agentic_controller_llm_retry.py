from __future__ import annotations

import pytest

from agents.agentic_controller import AgenticController
from llm.base import PermanentLLMProviderError


class _MissingCommandProvider:
    def __init__(self) -> None:
        self.calls = 0

    def generate(self, request):
        self.calls += 1
        raise PermanentLLMProviderError("CLI command not found: missing-cli")


def test_permanent_provider_error_is_not_retried():
    controller = object.__new__(AgenticController)
    provider = _MissingCommandProvider()
    controller.llm = provider

    with pytest.raises(PermanentLLMProviderError, match="CLI command not found"):
        controller._call_llm_with_retry(system_content="system", user_content="user")

    assert provider.calls == 1
