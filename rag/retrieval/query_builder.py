from __future__ import annotations


class RAGQueryBuilder:
    """阶段六:统一构造各 RAG purpose 的 query 文本。

    立场(规划 13.1 节):
    - 把 method_applicability / failure_feature / evidence_interpretation /
      limitation / formula / case_similarity / citation_grounding 七大 purpose
      的 query 文本集中在这里,避免各 agent / skill 各自拼 prompt;
    - 任何 LLM 改写都在 RAGAgent 之前,这里只做 *确定性* 拼接;
    - 检索效果若不理想,优先调本类的拼接逻辑,而不是动 retriever。
    """

    def build_method_applicability_query(
        self,
        method_name: str,
        asset_context: dict,
        quality_state: dict,
        diagnostic_question: str,
    ) -> str:
        speed = quality_state.get("speed_condition") or "unknown"
        asset_type = asset_context.get("asset_type") or "planetary_gearbox"
        return (
            f"Method applicability of {method_name} for {asset_type} fault diagnosis. "
            f"Operating condition: {speed}. "
            f"Question: {diagnostic_question}. "
            "Consider required inputs, limitations, contraindications, and failure modes."
        )

    def build_failure_feature_query(self, fault_type: str, current_features: list[str]) -> str:
        joined = ", ".join(current_features) or "none"
        return (
            f"Typical signal features for {fault_type} in planetary gearboxes. "
            f"Currently observed features: {joined}. "
            "Identify expected, missing, and confusing features."
        )

    def build_evidence_interpretation_query(
        self,
        evidence_type: str,
        observation: dict,
        asset_context: dict,
    ) -> str:
        observation_text = "; ".join(f"{k}={v}" for k, v in (observation or {}).items() if v is not None)
        return (
            f"Interpretation of evidence type {evidence_type} in "
            f"{asset_context.get('asset_type', 'planetary gearbox')} diagnosis. "
            f"Observation: {observation_text}. "
            "Cover supported hypotheses, limitations, and alternative explanations."
        )

    def build_limitation_query(self, method_name: str | None, evidence_type: str | None) -> str:
        target = method_name or evidence_type or "general analysis"
        return (
            f"Limitations and failure modes of {target} when applied to planetary gearbox diagnosis."
        )

    def build_formula_query(self, formula_name: str, asset_type: str) -> str:
        return f"Formula {formula_name} for {asset_type}, including assumptions and applicable configurations."

    def build_case_similarity_query(self, current_features: list[str], operating_condition: str | None) -> str:
        joined = ", ".join(current_features) or "none"
        return (
            f"Industrial cases with features: {joined}. "
            f"Operating condition: {operating_condition or 'unknown'}. "
            "Effective methods and misleading methods."
        )

    def build_citation_grounding_query(self, claim_text: str) -> str:
        return f"Authoritative source supporting the claim: {claim_text}"
