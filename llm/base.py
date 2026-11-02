from __future__ import annotations

from abc import ABC, abstractmethod

from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


class PermanentLLMProviderError(RuntimeError):
    """Provider configuration/request error that retrying cannot repair."""


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        raise NotImplementedError
