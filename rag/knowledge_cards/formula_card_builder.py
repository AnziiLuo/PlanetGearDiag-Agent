from __future__ import annotations

import re
from datetime import datetime, timezone

from core.ids import new_knowledge_card_id
from schemas.chunk_schema import DocumentChunk
from schemas.knowledge_card_schema import FormulaCard


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_FORMULA_LINE_RE = re.compile(r"([^\n]*[=≈∝][^\n]+)")


class FormulaCardBuilder:
    """Pulls formulas out of formula-typed chunks.

    Rule-based heuristic: take the first ``=``-bearing line as ``formula_text``.
    Variables are surfaced as raw tokens; refining them into a clean dict is
    deferred to the LLM extraction agent.
    """

    def build(self, document_id: str, chunks: list[DocumentChunk], asset_type: str = "planetary_gearbox") -> list[FormulaCard]:
        cards: list[FormulaCard] = []
        for chunk in chunks:
            if chunk.chunk_type != "formula":
                continue
            match = _FORMULA_LINE_RE.search(chunk.text)
            if not match:
                continue
            formula_text = match.group(1).strip()
            formula_name = self._guess_name(formula_text)
            cards.append(
                FormulaCard(
                    card_id=new_knowledge_card_id(),
                    formula_name=formula_name,
                    asset_type=asset_type,
                    formula_text=formula_text,
                    variables={},
                    assumptions=[],
                    applicable_configurations=[],
                    limitations=[],
                    related_skills=self._related_skills(formula_name),
                    source_document_ids=[document_id],
                    source_chunk_ids=[chunk.chunk_id],
                    created_at=utcnow_naive(),
                )
            )
        return cards

    @staticmethod
    def _guess_name(formula_text: str) -> str:
        lowered = formula_text.lower()
        if "gmf" in lowered or "f_gmf" in lowered or "mesh" in lowered:
            return "gear_mesh_frequency"
        if "bpfo" in lowered:
            return "bearing_outer_race_frequency"
        if "bpfi" in lowered:
            return "bearing_inner_race_frequency"
        if "ftf" in lowered:
            return "fundamental_train_frequency"
        if "carrier" in lowered or "f_c" in lowered:
            return "carrier_frequency"
        return "generic_formula"

    @staticmethod
    def _related_skills(name: str) -> list[str]:
        if "gear_mesh" in name or "carrier" in name:
            return ["gmf_sideband_detector", "peak_to_theory_matcher"]
        if "bearing" in name:
            return ["envelope_spectrum"]
        return []
