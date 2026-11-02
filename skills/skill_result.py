"""skill 通用返回结构 ``SkillResult``。

每个 skill 的 ``run`` 方法必须返回 SkillResult，
内含 output / analysis_result / peak_table / artifacts / evidences。

``analysis_result.peak_table_id`` 与 ``peak_table.peak_table_id``
通过 ``finalize_skill_result`` 自动同步。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from schemas.analysis_schema import AnalysisResult
from schemas.artifact_schema import ArtifactRecord
from schemas.evidence_schema import EvidenceObject
from schemas.peak_schema import PeakTable


class SkillResult(BaseModel):
    output: dict[str, object] = Field(default_factory=dict)
    evidences: list[EvidenceObject] = Field(default_factory=list)
    analysis_result: AnalysisResult | None = None
    peak_table: PeakTable | None = None
    artifacts: list[ArtifactRecord] = Field(default_factory=list)
