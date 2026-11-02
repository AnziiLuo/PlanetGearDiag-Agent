from __future__ import annotations

from llm.base import LLMProvider
from schemas.llm_schema import LLMGenerateRequest, LLMGenerateResponse


class MockLLMProvider(LLMProvider):
    name = "mock"

    def generate(self, request: LLMGenerateRequest) -> LLMGenerateResponse:
        content = request.messages[-1].content if request.messages else ""
        response = '{"selected_question":{"question_text":"Which evidence gap should be reduced next?","question_type":"context_completion","related_hypotheses":[],"expected_information_gain":0.5,"urgency":0.5,"reason":"mock_default","suggested_skill_groups":[]},"rejected_questions":[],"current_uncertainties":[],"reasoning_summary":"mock_default","stop_recommended":false,"stop_reason":null}'
        if "tool_selection" in content:
            response = '{"decision_type":"select_tool","selected_skill_name":"welch_psd","selection_rationale":"stable_frequency_baseline","expected_information_gain":0.62}'
            if "order_preferred" in content:
                response = '{"decision_type":"select_tool","selected_skill_name":"order_spectrum","selection_rationale":"order_domain_needed","expected_information_gain":0.67}'
        if "stop_evaluator" in content:
            response = '{"decision":"continue","reason":"insufficient_evidence","should_stop":false,"stop_type":"continue","evidence_sufficiency":"partial","recommended_final_action":"continue_analysis","warnings":[]}'
        return LLMGenerateResponse(raw_text=response, usage={"input_tokens": 1, "output_tokens": 1})
