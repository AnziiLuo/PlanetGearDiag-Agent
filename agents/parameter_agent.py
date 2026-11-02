"""ParameterAgent。

职责:为 ToolSelectionAgent 选定的 skill 生成可执行参数。流程:
1. 从 SignalRepository 取信号 / 通道 / segment 等基础上下文。
2. 用 ``ParameterResolver`` 按规则生成参数(segment_selector / band_parameter_builder /
   spectral_parameter_builder / order_parameter_builder / tsa_parameter_builder /
   unit_guard 共同协作)。
3. 用 ``ParameterPolicy`` (包装 ``ParameterValidator``) 做硬约束校验:band 必须 < Nyquist、
   阶次分析必须有 phase curve、变速 + PSD 主证据要降权等。
4. 输出 ``ParameterPlan`` + ``ValidationRecord`` 列表,标记 ``requires_human_confirmation``
   时由 HumanGateAgent 决定是否暂停。

硬约束: 参数来源必须可追溯(``ParameterSource.source`` 字段),不允许出现
"agent 凭感觉给的数字"。
"""
from __future__ import annotations

from agents.base_agent import BaseAgent
from agents.policies.parameter_policy import ParameterPolicy
from core.ids import new_parameter_plan_id
from parameterization.parameter_resolver import ParameterResolver
from parameterization.parameter_validator import ParameterValidator
from schemas.analysis_schema import SignalSelection
from schemas.parameter_schema import ParameterPlan, ParameterSource, ValidationRecord


_ENVELOPE_SKILLS_SET = {"envelope_spectrum"}


class ParameterAgent(BaseAgent):
    """Parameter Agent。"""

    def __init__(
        self,
        llm_provider,
        *,
        resolver: ParameterResolver | None = None,
        validator: ParameterValidator | None = None,
    ) -> None:
        super().__init__(llm_provider)
        self.resolver = resolver
        self.validator = validator
        # ParameterPolicy 是 validator 的薄包装,提供"是否需要 human"的统一判断
        self.policy = ParameterPolicy(validator) if validator is not None else None

    def build_parameter_plan(
        self,
        agent_run_id: str,
        step_index: int,
        skill_name: str,
        diagnostic_question: str,
        signal_ids: list[str],
        usable_segment_ids: list[str],
        signal_repository,
        blackboard_summary: dict[str, object] | None = None,
        user_overrides: dict[str, object] | None = None,
    ) -> tuple[ParameterPlan, list[ValidationRecord]]:
        """为指定 skill 生成 ParameterPlan + ValidationRecord 列表。

        返回值约束:
        - ``ParameterPlan.validation_passed = False`` 时,主循环不应执行 skill。
        - ``ParameterPlan.requires_human_confirmation = True`` 时, HumanGateAgent
          会创建 HumanGateRequest, AgentRun 进入 waiting_human_gate。

        ``user_overrides`` (since PoC v2 修复): 可选. 让上游 (agentic_controller 之类)
        把 LLM / user 的参数 override 透传给 ``ParameterResolver``. Resolver 的各
        builder (BandParameterBuilder 等) 把 "user" 列为最高优先级; 如果这里仍传
        ``None`` (旧 agent_runtime 行为保留), LLM override 走不到 user 优先级分支.

        为兼容 LLM 两种 override 写法, 如果 skill 属于 envelope 类且 overrides 里
        出现扁平的 ``low_hz`` / ``high_hz``, 会归一化为嵌套的 ``band`` 字段 (这才是
        ``BandParameterBuilder`` 期望的 schema).
        """
        # 归一化 envelope band override: 扁平 → 嵌套
        normalized_overrides: dict[str, object] = dict(user_overrides or {})
        if (
            skill_name in _ENVELOPE_SKILLS_SET
            and "band" not in normalized_overrides
            and ("low_hz" in normalized_overrides or "high_hz" in normalized_overrides)
        ):
            band: dict[str, object] = {}
            if "low_hz" in normalized_overrides:
                band["low_hz"] = normalized_overrides.pop("low_hz")
            if "high_hz" in normalized_overrides:
                band["high_hz"] = normalized_overrides.pop("high_hz")
            normalized_overrides["band"] = band

        # 1) 选信号 / 通道 / segment(默认取第一个;ParameterResolver 之后会精化)
        signal_id = signal_ids[0] if signal_ids else ""
        signal = signal_repository.get(signal_id) if signal_id else None
        channel_name = "CH1"
        if signal is not None and signal.channel_names:
            channel_name = str(signal.channel_names[0])
        selection = SignalSelection(
            signal_id=signal_id,
            channel_name=channel_name,
            segment_id=usable_segment_ids[0] if usable_segment_ids else None,
        )

        # 2) 给定 skill 的"硬编码默认值",作为 ParameterResolver 失败时的兜底
        # 同时把 signal_id / channel_name / segment_id 平铺到顶层 —— 多个 data_quality
        # skill (signal_profile / sampling_check / saturation_check / ...) 直接读
        # ``parameters["signal_id"]`` 而不是 ``parameters["signal_selection"]["signal_id"]``。
        # 平铺后两种 schema 都能命中,避免 agent 走某些 skill 时拿到空 signal_id。
        legacy_parameters: dict[str, object] = {
            "signal_selection": selection.model_dump(),
            "signal_id": signal_id,
            "channel_name": channel_name,
            "segment_id": usable_segment_ids[0] if usable_segment_ids else None,
            "diagnostic_question": diagnostic_question,
        }
        if skill_name in {"welch_psd", "gmf_sideband_detector", "peak_to_theory_matcher"}:
            estimated_samples = max(
                int((signal.duration_sec if signal is not None else 1.0) * (signal.sampling_rate_hz if signal is not None else 1.0)),
                4,
            )
            legacy_parameters["nperseg"] = int(min(1024, estimated_samples))
            legacy_parameters["overlap"] = 0.5
        # NOTE: 旧的 envelope_spectrum 硬编码 low_hz=1200 / high_hz=2400 已移除 —
        # 那个兜底对低频故障 (几百 Hz) 完全错误, 且会掩盖 ParameterResolver 的智能推断.
        # 现在只有 ParameterResolver 的 BandParameterBuilder 输出 band, 如果没有
        # 前序 spectral_kurtosis / fast_kurtogram evidence, 会落到 unsafe_default
        # (0.4~0.85 Nyquist) 并触发 requires_human_confirmation, 这比给错的固定值安全.

        # 3) 用 ParameterResolver 按规则生成结构化参数
        sources: list[ParameterSource] = []
        structured_issues = []
        if self.resolver is not None:
            try:
                resolved_params, sources = self.resolver.resolve(
                    skill_name=skill_name,
                    context=self._build_context(signal, blackboard_summary, usable_segment_ids, diagnostic_question),
                    user_overrides=normalized_overrides or None,
                )
                legacy_parameters.update(resolved_params)
            except Exception:  # pragma: no cover - defensive
                sources = []
        # 4) ParameterPolicy 做硬约束校验,产出 ValidationIssue 列表
        if self.policy is not None:
            try:
                _, structured_issues = self.policy.review(
                    skill_name=skill_name,
                    parameters=legacy_parameters,
                    context=self._build_context(signal, blackboard_summary, usable_segment_ids, diagnostic_question),
                )
            except Exception:  # pragma: no cover
                structured_issues = []

        # 5) 把 high severity 问题汇总为 legacy issue 字符串(便于 UI / log 显示)
        legacy_issue_strings: list[str] = []
        if skill_name.startswith("order_") and not selection.segment_id:
            legacy_issue_strings.append("order-domain analysis has no preferred segment_id; fallback to full signal")
        legacy_issue_strings.extend(
            f"{issue.field}: {issue.message}" for issue in structured_issues if issue.severity == "high"
        )

        validation_passed = not any(issue.severity == "high" for issue in structured_issues)
        # ParameterResolver 可能注入 requires_human_confirmation,优先使用其判断
        requires_human = bool(legacy_parameters.pop("requires_human_confirmation", False))
        if not requires_human and self.policy is not None:
            requires_human = ParameterPolicy.requires_human(structured_issues)

        plan = ParameterPlan(
            parameter_plan_id=new_parameter_plan_id(),
            agent_run_id=agent_run_id,
            step_index=step_index,
            skill_name=skill_name,
            signal_selection=selection,
            parameters=legacy_parameters,
            validation_passed=validation_passed,
            validation_issues=legacy_issue_strings,
            requires_human_confirmation=requires_human,
            human_confirmation_reason="Ambiguous parameter requires human review." if requires_human else None,
            parameter_sources=sources,
            structured_validation_issues=structured_issues,
            diagnostic_question=diagnostic_question,
        )
        # 至少返回一条 pass 记录,保证 ValidationRecordRepository 永远有内容
        records = [
            ValidationRecord(
                validation_record_id="",
                agent_run_id=agent_run_id,
                step_index=step_index,
                rule_name="diagnostic_question_present",
                status="pass",
                message="diagnostic_question is attached to tool parameters",
            )
        ]
        if legacy_issue_strings:
            records.append(
                ValidationRecord(
                    validation_record_id="",
                    agent_run_id=agent_run_id,
                    step_index=step_index,
                    rule_name="parameter_issues",
                    status="warn",
                    message="; ".join(legacy_issue_strings),
                )
            )
        return plan, records

    @staticmethod
    def _build_context(signal, blackboard_summary, usable_segment_ids, diagnostic_question):
        """构造 ParameterResolver / ParameterPolicy 共用的 context dict。

        PR 1.5: 把 ``theoretical_reference_summary`` 中的 4 个字段
        (``gmf_harmonics_hz`` / ``gmf_orders`` / ``min_sideband_spacing_hz`` /
        ``default_reference_member``) 平铺到 top-level；从
        ``latest_recommended_bands`` 取 ``spectral_kurtosis`` /
        ``fast_kurtogram`` 的 band 推荐值。这样 5 个 builder 的"智能推断"分支才会真生效。
        """
        sampling_rate = float(getattr(signal, "sampling_rate_hz", 0.0) or 0.0) if signal is not None else 0.0
        duration = float(getattr(signal, "duration_sec", 0.0) or 0.0) if signal is not None else 0.0
        segment_length_samples = int(sampling_rate * duration) if sampling_rate > 0 and duration > 0 else 0
        ctx: dict[str, object] = {
            "session_id": (blackboard_summary or {}).get("session_id", "") if blackboard_summary else "",
            "signal_id": getattr(signal, "signal_id", "") if signal is not None else "",
            "sampling_rate_hz": sampling_rate,
            "duration_sec": duration,
            "segment_length_samples": segment_length_samples,
            "diagnostic_question": diagnostic_question,
            "usable_segments": [{"segment_id": sid, "quality_score": 1.0} for sid in (usable_segment_ids or [])],
        }
        if blackboard_summary:
            ctx["quality_state"] = blackboard_summary.get("quality_state", {})
            ref_summary = blackboard_summary.get("theoretical_reference_summary", {}) or {}
            ctx["theoretical_reference_summary"] = ref_summary
            # PR 1.5: 平铺 4 个 builder 期望字段（top-level，与 ParameterResolver 期望一致）
            if isinstance(ref_summary, dict):
                ctx["gmf_harmonics_hz"] = list(ref_summary.get("gmf_harmonics_hz") or [])
                ctx["gmf_orders"] = list(ref_summary.get("gmf_orders") or [])
                if ref_summary.get("min_sideband_spacing_hz") is not None:
                    ctx["min_sideband_spacing_hz"] = ref_summary["min_sideband_spacing_hz"]
                # C2: 全参照集最小相邻间距 (分辨率需求语义)
                if ref_summary.get("min_reference_gap_hz") is not None:
                    ctx["min_reference_gap_hz"] = ref_summary["min_reference_gap_hz"]
                # B3: speed_refiner 写回的转速精修比例, 供匹配类 skill 作参照初值
                if ref_summary.get("refined_speed_scale") is not None:
                    ctx["refined_speed_scale"] = ref_summary["refined_speed_scale"]
                ctx["default_reference_member"] = ref_summary.get(
                    "default_reference_member", "input_member"
                )
            # PR 1.5: 从 evidence 拉到的 recommended_band 平铺为 builder 期望的两个字段
            bands = blackboard_summary.get("latest_recommended_bands") or {}
            if isinstance(bands, dict):
                sk = bands.get("spectral_kurtosis")
                if isinstance(sk, dict) and sk.get("low_hz") is not None:
                    ctx["spectral_kurtosis_recommended_band"] = sk
                kg = bands.get("fast_kurtogram")
                if isinstance(kg, dict) and kg.get("low_hz") is not None:
                    ctx["fast_kurtogram_best_band"] = kg
        return ctx
