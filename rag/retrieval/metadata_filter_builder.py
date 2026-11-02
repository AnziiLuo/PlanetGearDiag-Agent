from __future__ import annotations


class MetadataFilterBuilder:
    """Build soft metadata filters for retrieval.

    Returns a dict of "preferred" tag values; the retrievers use these to
    boost matches rather than to hard-exclude documents.
    """

    def build(self, session_context: dict | None, purpose: str) -> dict:
        session_context = session_context or {}
        filters: dict[str, list[str]] = {}
        asset_type = session_context.get("asset_type")
        if asset_type:
            filters["asset_types"] = [asset_type, "rotating_machinery"]
        speed_condition = (session_context.get("quality_state") or {}).get("speed_condition")
        if speed_condition:
            filters["operating_conditions"] = [speed_condition, "unknown"]
        signal_types = session_context.get("signal_types")
        if signal_types:
            filters["signal_types"] = list(signal_types)

        if purpose in {"method_applicability", "limitation"}:
            method = session_context.get("selected_skill_name")
            if method:
                filters["methods"] = [method]
        if purpose == "failure_feature":
            fault_type = session_context.get("focused_fault_type")
            if fault_type:
                filters["fault_types"] = [fault_type]
        if purpose == "case_similarity":
            filters["chunk_types"] = ["case"]
        if purpose == "formula":
            filters["chunk_types"] = ["formula"]
        return filters
