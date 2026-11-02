"""``file_metadata_check`` 示例 skill —— 阶段 1 第二条链路验证 skill。

与 ``signal_profile`` 不同：

* ``signal_profile`` 只看 SignalRepository 中保存的元数据；
* ``file_metadata_check`` 进一步验证物理文件是否仍在 object store 里、文件大小
  是否与数据库登记的一致、文件是否非空。

这条 skill 的存在是为了证明：阶段 1 已经能把 *DB 元数据* 与 *对象存储* 联动起来，
后续阶段加任何 skill 时都可复用同一套精确度（exact-size、actual-existence）。
"""
from __future__ import annotations

from typing import Any

from core.ids import new_evidence_id
from schemas.evidence_schema import EvidenceObject, EvidenceSupport
from schemas.skill_schema import SkillActionCard
from skills.base_skill import BaseSkill, SkillExecutionContext
from skills.skill_result import SkillResult


FILE_METADATA_CHECK_ACTION_CARD = SkillActionCard(
    name="file_metadata_check",
    description=(
        "Verify that the signal file recorded in the SignalRepository still exists "
        "in the object store and matches the recorded size."
    ),
    diagnostic_intents=["verify_file_exists", "verify_file_size_match"],
    required_inputs=["signal_id"],
    outputs=["file_exists", "file_size_match", "file_metadata_check_evidence"],
    # 一定要明确这条 skill 不能证明的事，避免后续被误用
    does_not_prove=[
        "gear_fault",
        "fault_component_location",
        "signal_quality_sufficient_for_frequency_analysis",
    ],
)


class FileMetadataCheckSkill(BaseSkill):
    """检查信号文件物理存在性 + 大小一致性。"""

    action_card = FILE_METADATA_CHECK_ACTION_CARD

    def run(
        self, context: SkillExecutionContext, parameters: dict[str, Any]
    ) -> SkillResult:
        signal_id = str(parameters.get("signal_id", ""))
        signal_repo = context.repositories["signal_repository"]
        # 阶段 1 不要求 object_store 一定在 repositories 里 —— 旧测试可能没传，
        # 这里允许通过参数传入便于注入；最终都期望 ``ObjectStore`` 接口。
        object_store = (
            context.repositories.get("object_store")
            or parameters.get("object_store")
        )
        if object_store is None:
            raise ValueError(
                "file_metadata_check requires 'object_store' in repositories or parameters"
            )

        signal = signal_repo.get(signal_id)
        if signal is None:
            raise ValueError(f"signal not found: {signal_id}")

        # 调用 object_store 解析 file_uri 为本地路径，再做一次存在性 + 大小校验
        resolved = object_store.resolve_uri(signal.file_uri)
        file_exists = resolved.exists()
        actual_size = resolved.stat().st_size if file_exists else 0
        size_matches = file_exists and actual_size == signal.file_size_bytes

        output: dict[str, Any] = {
            "signal_id": signal.signal_id,
            "file_uri": signal.file_uri,
            "file_exists": file_exists,
            "expected_size_bytes": signal.file_size_bytes,
            "actual_size_bytes": actual_size,
            "size_matches": size_matches,
        }

        # 根据检查结果生成不同的 EvidenceObject，但全部走同一条契约
        supports: list[EvidenceSupport] = []
        limitations: list[str] = [
            "This skill only verifies that the file exists and the on-disk size matches "
            "the DB-recorded size. It does not validate signal content.",
        ]
        confidence_hint = 0.8 if size_matches else 0.3
        if size_matches:
            supports.append(
                EvidenceSupport(
                    hypothesis="data_is_available_for_basic_analysis",
                    support_strength=0.8,
                )
            )
        else:
            limitations.append(
                "Object store file is missing or size mismatches recorded metadata; "
                "downstream skills should treat this signal as untrusted."
            )

        evidence = EvidenceObject(
            evidence_id=new_evidence_id(),
            session_id=context.session_id,
            evidence_type="file_metadata_check",
            method="file_metadata_check",
            confidence_hint=confidence_hint,
            observed=output,
            supports=supports,
            does_not_prove=list(self.action_card.does_not_prove),
            limitations=limitations,
            quality_flags=["file_exists" if file_exists else "file_missing"],
        )
        return SkillResult(output=output, evidences=[evidence])
