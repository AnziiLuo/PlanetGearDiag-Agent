from __future__ import annotations

from dataclasses import dataclass

from llm.base import LLMProvider


@dataclass
class AgentResult:
    message: str
    payload: dict[str, object]


class BaseAgent:
    def __init__(self, llm_provider: LLMProvider):
        self.llm_provider = llm_provider
