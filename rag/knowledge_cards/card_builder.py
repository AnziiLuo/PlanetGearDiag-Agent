from __future__ import annotations

from typing import Iterable

from rag.knowledge_cards.card_validator import CardValidator
from rag.knowledge_cards.case_card_builder import CaseCardBuilder
from rag.knowledge_cards.fault_feature_card_builder import FaultFeatureCardBuilder
from rag.knowledge_cards.formula_card_builder import FormulaCardBuilder
from rag.knowledge_cards.limitation_card_builder import LimitationCardBuilder
from rag.knowledge_cards.manual_card_builder import ManualCardBuilder
from rag.knowledge_cards.method_card_builder import MethodCardBuilder
from rag.knowledge_cards.paper_card_builder import PaperCardBuilder
from schemas.chunk_schema import DocumentChunk
from schemas.document_schema import DocumentRecord


class KnowledgeCardBuilder:
    """阶段六:协调多类知识卡构建器的总入口。

    立场(规划 11 节):
    - 把 PaperCard / MethodCard / FaultFeatureCard / FormulaCard / CaseCard /
      LimitationCard / ManualCard 全部生成出来,由 ingest_pipeline 一次写库;
    - 每张卡都过 ``CardValidator`` 校验,失败的卡片不入库,只在 warnings 中说明;
    - 阶段 6 走规则版,后续可在每个 sub-builder 独立替换为 LLM 抽取,接口稳定。

    返回:
    - ``(cards, warnings)``,cards 为各类 pydantic 模型混合列表,
      上层可按 ``isinstance`` 或 ``card_type`` 过滤。
    """

    def __init__(
        self,
        *,
        paper_builder: PaperCardBuilder | None = None,
        method_builder: MethodCardBuilder | None = None,
        fault_feature_builder: FaultFeatureCardBuilder | None = None,
        formula_builder: FormulaCardBuilder | None = None,
        case_builder: CaseCardBuilder | None = None,
        limitation_builder: LimitationCardBuilder | None = None,
        manual_builder: ManualCardBuilder | None = None,
        validator: CardValidator | None = None,
    ) -> None:
        self.paper_builder = paper_builder or PaperCardBuilder()
        self.method_builder = method_builder or MethodCardBuilder()
        self.fault_feature_builder = fault_feature_builder or FaultFeatureCardBuilder()
        self.formula_builder = formula_builder or FormulaCardBuilder()
        self.case_builder = case_builder or CaseCardBuilder()
        self.limitation_builder = limitation_builder or LimitationCardBuilder()
        self.manual_builder = manual_builder or ManualCardBuilder()
        self.validator = validator or CardValidator()

    def build_cards_for_document(
        self,
        document: DocumentRecord,
        chunks: list[DocumentChunk],
    ) -> tuple[list, list[str]]:
        cards: list = []
        cards.extend(self.paper_builder.build(document, chunks))
        cards.extend(self.method_builder.build(document.document_id, chunks))
        cards.extend(self.fault_feature_builder.build(document, chunks))
        cards.extend(self.formula_builder.build(document.document_id, chunks))
        cards.extend(self.case_builder.build(document, chunks))
        cards.extend(self.limitation_builder.build(document.document_id, chunks))
        cards.extend(self.manual_builder.build(document, chunks))

        warnings: list[str] = []
        for card in cards:
            warnings.extend(self._prefixed_warnings(card.card_id, self.validator.validate(card)))
        return cards, warnings

    @staticmethod
    def _prefixed_warnings(card_id: str, items: Iterable[str]) -> list[str]:
        return [f"{card_id}:{w}" for w in items]
