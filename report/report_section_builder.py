from __future__ import annotations

from report.localization import localized_report, tr
from reasoning.localization import localize_system_payload

from datetime import datetime, timezone
from typing import Any

from report._reasoning_utils import action_label, bare_ev_refs, collect_react_messages, msg_payload, msg_step
from schemas.report_claim_schema import ReportClaim
from schemas.report_section_schema import ReportSection


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _stringify(items: list[Any] | None) -> list[str]:
    """Coerce a list of strings or evidence-link dicts into bare strings."""
    out: list[str] = []
    for item in items or []:
        if item is None:
            continue
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            if "hypothesis_id" in item:
                out.append(str(item.get("hypothesis_id")))
            elif "name" in item:
                out.append(str(item.get("name")))
            else:
                out.append(str(item))
        else:
            out.append(str(item))
    return out


class ReportSectionBuilder:
    """Renders Markdown for each section by composing claims with structured context.

    The system uses deterministic templates rather than free-form LLM writing so that
    every sentence in the report can be traced back to evidence/claims in the
    blackboard.
    """

    @localized_report
    def build_section(
        self,
        section: ReportSection,
        context: dict[str, Any],
        claims: list[ReportClaim],
    ) -> ReportSection:
        context = localize_system_payload(context, context.get("language", "zh"))
        method = getattr(self, f"build_{section.section_type}", None)
        if method is None:
            method = self.build_generic
        section.content_markdown = method(section, context, claims)
        section.linked_claim_ids = [c.claim_id for c in claims]
        evidence_ids: set[str] = set()
        artifact_ids: set[str] = set()
        citation_ids: set[str] = set()
        for c in claims:
            evidence_ids.update(c.linked_evidence_ids)
            artifact_ids.update(c.linked_artifact_ids)
            citation_ids.update(c.linked_citation_ids)
        section.linked_evidence_ids = sorted(evidence_ids)
        section.linked_artifact_ids = sorted(artifact_ids)
        section.linked_citation_ids = sorted(citation_ids)
        section.updated_at = _utcnow_naive()
        return section

    # --- per-section markdown ---------------------------------------------------

    @staticmethod
    def _evidence_structure_line(hyp: dict[str, Any], context: dict[str, Any]) -> str:
        """H1 (PoC改进建议): 假设的证据结构一行摘要 —— 支持证据数 / 独立域数 / 最强族完整度。

        分差小时读者需要的不是两个名字, 而是两者证据结构的差异 (族完整性/独立域数)。
        """
        support_ids = set(hyp.get("supporting_evidence_ids") or [])
        n_support = len(support_ids)
        domains: set[str] = set()
        best_family = 0
        best_family_name = None
        for ev in context.get("evidence") or []:
            if not ev or ev.get("evidence_id") not in support_ids:
                continue
            etype = str(ev.get("evidence_type") or "")
            if "order" in etype:
                domains.add("order")
            elif "envelope" in etype or etype == "resonance_demodulation":
                domains.add("envelope")
            elif "tsa" in etype or "synchronous" in etype:
                domains.add("tsa")
            else:
                domains.add("spectral")
            for fam in (ev.get("observed") or {}).get("family_summary") or []:
                if not isinstance(fam, dict):
                    continue
                try:
                    completeness = int(fam.get("family_completeness") or 0)
                except (TypeError, ValueError):
                    continue
                if completeness > best_family:
                    best_family = completeness
                    best_family_name = fam.get("name")
        fam_txt = tr(', 最强谐波族 {_0}(完整度{_1})').format(_0=(best_family_name), _1=(best_family)) if best_family >= 2 else ""
        return tr('支持证据 {_0} 条, 独立域 {_1} 个{_2}').format(_0=(n_support), _1=(len(domains)), _2=(fam_txt))

    def build_executive_summary(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        lines: list[str] = []
        lines.append(tr('本报告基于上传的行星齿轮箱振动信号、设备构型信息、信号处理结果、证据图和知识库检索结果生成。'))
        top = (context.get("top_hypotheses") or [None])
        leader = top[0]
        if leader:
            display_name = leader.get("name") or leader.get("description", tr('首要假设'))
            confidence = leader.get("confidence_level", "unknown")
            lines.append(
                tr('当前支持度最高的候选状态为:**{_0}**, 置信等级为 **{_1}**.').format(_0=(display_name), _1=(confidence))
            )
            # H1 (PoC改进建议): top-2 + 分差 + 各自证据结构呈现 —— 分差 <0.15 时明示
            # "竞争性假设", 防"榜首=结论"的呈现误导 (旧 PoC 的 LLM 叙事曾不得不在正文里反驳自家榜首)。
            lines.append(tr('- 榜首证据结构: {_0}.').format(_0=(self._evidence_structure_line(leader, context))))
            runner_up = top[1] if len(top) > 1 else None
            if runner_up:
                gap = None
                try:
                    gap = float(leader.get("current_score") or 0.0) - float(runner_up.get("current_score") or 0.0)
                except (TypeError, ValueError):
                    gap = None
                ru_name = runner_up.get("name") or tr('次要假设')
                ru_conf = runner_up.get("confidence_level", "unknown")
                lines.append(tr('- 次名证据结构 ({_0}): {_1}.').format(_0=(ru_name), _1=(self._evidence_structure_line(runner_up, context))))
                if gap is not None and gap < 0.15:
                    lines.append(
                        tr('⚠️ **竞争性假设**: 次名 **{_0}** (置信 {_1}) 与榜首分差仅 {_2:.3f} (<0.15), 两者在当前证据下不可判别 —— 榜首应读作"当前覆盖下最合理"而非"已排除次名", 判别所需的补充证据见"反证、局限与替代解释"章节.').format(_0=(ru_name), _1=(ru_conf), _2=(gap))
                    )
                elif gap is not None:
                    lines.append(tr('次名假设: **{_0}** (置信 {_1}, 分差 {_2:.3f}).').format(_0=(ru_name), _1=(ru_conf), _2=(gap)))
            # 把 verdict 字段也塞进 content_json, 让 HTMLRenderer 的 hero 直接拿;
            # 即使 LLM 后续 rewrite content_markdown, content_json 不会被覆盖.
            # severity: hypotheses 表无该字段, 回退 context.auto_severity
            # (report_context_builder 经 severity_calibrator 确定性计算)。
            section.content_json = {
                **(section.content_json or {}),
                "top_hypothesis": display_name,
                "confidence": confidence,
                "severity": leader.get("severity")
                or leader.get("severity_level")
                or (context.get("auto_severity") or {}).get("severity")
                or "unknown",
            }
        contradictions = context.get("contradictions") or []
        if contradictions:
            lines.append(tr('注意:当前结论存在以下反证或限制.'))
            for ctr in contradictions[:3]:
                lines.append(f"- {ctr.get('message', '')}")
        lines.append(tr('报告中的诊断结论应作为工程辅助判断, 需结合现场工况、复测数据和专家复核.'))
        return "\n\n".join(lines)

    def build_task_and_data(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        sess = context.get("session") or {}
        signals = context.get("signals") or []
        lines: list[str] = []
        lines.append(tr('用户目标：{_0}').format(_0=(sess.get('user_goal', tr('未指定')))))
        lines.append(tr('信号数量：{_0}').format(_0=(len(signals))))
        for sig in signals:
            if not sig:
                continue
            _fname = sig.get("filename")
            _sid = sig.get("signal_id", "")
            _sig_label = f"{_fname}（{_sid}）" if _fname else _sid
            lines.append(
                tr('- 信号 {_0}：采样率 {_1} Hz，时长 {_2} s，通道数 {_3}，含转速通道：{_4}。').format(_0=(_sig_label), _1=(sig.get('sampling_rate_hz', 'N/A')), _2=(sig.get('duration_sec', 'N/A')), _3=(sig.get('channel_count', 'N/A')), _4=(tr('是') if sig.get('tachometer_available') else tr('否')))
            )
            nominal_speed = sig.get("nominal_speed")
            if isinstance(nominal_speed, dict):
                lines.append(
                    tr('  - 信号级名义转速：{_0} {_1} {_2}（来源：signals.metadata_json.nominal_speed）').format(_0=(nominal_speed.get('member', 'unknown')), _1=(nominal_speed.get('value', 'N/A')), _2=(nominal_speed.get('unit', '')))
                )
            else:
                lines.append(tr('  - 信号级名义转速：未提供'))
        return "\n".join(lines)

    def build_asset_and_context(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        asset = context.get("asset") or {}
        if not asset:
            return tr('未提供设备构型信息。')
        lines: list[str] = [
            tr('设备名称：{_0}').format(_0=(asset.get('asset_name', tr('未知')))),
            tr('齿轮箱类型：{_0}').format(_0=(asset.get('gearbox_type', tr('未知')))),
        ]
        config = asset.get("gear_config") or {}
        if config:
            lines.append(tr('齿轮构型参数：'))
            # nominal_speed 属于信号采集工况, 不在资产构型段展示 (工况信息见任务与数据说明)。
            for key, value in config.items():
                if key == "nominal_speed":
                    continue
                lines.append(f"- {key}: {value}")
        sensors = asset.get("sensors") or []
        if sensors:
            lines.append(tr('传感器：'))
            for s in sensors:
                lines.append(f"- {s}")
        return "\n".join(lines)

    def build_data_quality(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        reports = context.get("quality_reports") or []
        if not reports:
            return tr('未提供数据质量评估。')
        lines: list[str] = []
        for qr in reports:
            if not qr:
                continue
            lines.append(
                tr('- 信号 {_0}：整体质量 {_1}。').format(_0=(qr.get('signal_id', '')), _1=(qr.get('overall_quality', 'unknown')))
            )
            for warn in qr.get("global_warnings", []) or []:
                lines.append(tr('  - 警告：{_0}').format(_0=(warn)))
        return "\n".join(lines)

    def build_theoretical_reference(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        ref = context.get("theoretical_reference")
        if not ref:
            return tr('未提供理论频率与阶次参照。')
        lines: list[str] = [
            tr('参考可靠性：{_0}').format(_0=(ref.get('reliability', 'unknown'))),
        ]
        speed_ref = context.get("speed_reference") or ref.get("speed_reference") or {}
        if isinstance(speed_ref, dict):
            source = speed_ref.get("source", "missing")
            source_path = speed_ref.get("source_path")
            nominal_speed = speed_ref.get("nominal_speed")
            if source == "signal":
                lines.append(tr('理论转速来源：{_0}').format(_0=(source_path or 'signals.metadata_json.nominal_speed')))
            elif source == "asset":
                lines.append(tr('理论转速来源：{_0}（旧数据 fallback）').format(_0=(source_path or 'assets.gear_config.nominal_speed')))
            elif nominal_speed:
                lines.append(tr('理论转速来源：报告生成时推断；历史 theoretical_reference 未记录来源。'))
            else:
                lines.append(tr('理论转速来源：未记录。'))
            if isinstance(nominal_speed, dict):
                lines.append(
                    tr('- 名义转速：{_0} {_1} {_2}').format(_0=(nominal_speed.get('member', 'unknown')), _1=(nominal_speed.get('value', 'N/A')), _2=(nominal_speed.get('unit', '')))
                )
            if speed_ref.get("signal_id"):
                lines.append(tr('- 关联信号：{_0}').format(_0=(speed_ref.get('signal_id'))))
            for warn in speed_ref.get("warnings", []) or []:
                lines.append(tr('- 警告：{_0}').format(_0=(warn)))
        member_speeds = ref.get("member_speeds") or []
        if member_speeds:
            lines.append(tr('构件转速：'))
            for ms in member_speeds:
                lines.append(f"- {ms}")
        gmf = ref.get("mesh_frequency") or {}
        if gmf:
            lines.append(f"GMF：{gmf}")
        for warn in ref.get("warnings", []) or []:
            lines.append(tr('- 警告：{_0}').format(_0=(warn)))
        return "\n".join(lines)

    def build_analysis_process(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        steps = context.get("agent_steps") or []
        tool_calls = context.get("tool_calls") or []
        if not steps and not tool_calls:
            return tr('未提供分析过程或工具轨迹。')
        lines: list[str] = []
        for step in steps:
            if not step:
                continue
            lines.append(
                tr('- 步骤 {_0}：{_1} （状态：{_2}）').format(_0=(step.get('step_index', '?')), _1=(step.get('planner_question', '')), _2=(step.get('status', '')))
            )
        if tool_calls and not steps:
            for tc in tool_calls[:20]:
                if not tc:
                    continue
                lines.append(
                    tr('- 工具调用：{_0}（{_1}）').format(_0=(tc.get('skill_name', '')), _1=(tc.get('status', '')))
                )
        return "\n".join(lines)

    def build_reasoning_timeline(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        """分层渲染 LLM 思路时间线.

        - 决策摘要时间线: reasoning_trace claim (决策节点摘要) 按 [step N] 排序;
        - 完整专家分析记录: 直接读 context["reasoning_messages_by_type"] 的 react_*
          thought 原文, 不经 claim (守卫会扫 claim_text, 见 报告详细思路修改方案.md)。
          HTML 经 md_in_html 渲染为 <details> 折叠; DOCXRenderer 剥离标签退化为
          分节纯文本; 本 section 在 NARRATIVE_SECTIONS 白名单外, 不会被 LLM 重写。
        没有 PoC 模式记录 (agent_messages 空) 时给一个提示, 不留空段.
        """
        react_msgs = collect_react_messages(context.get("reasoning_messages_by_type") or {})
        if not claims and not react_msgs:
            return (
                tr('_无 LLM 思路记录 (本次诊断未通过 PoC 模式跑, 或 agent_messages 表未关联)._ 若需要看专家叙事, 请用 ``scripts/run_agentic_poc_v2.py`` 触发 LLM controller.')
            )
        import re as _re

        def _step_key(c: ReportClaim) -> int:
            m = _re.search(r"\[step (-?\d+)\]", c.claim_text or "")
            return int(m.group(1)) if m else 9_999

        lines: list[str] = []
        ordered = sorted(claims, key=_step_key)
        if ordered:
            lines += [
                tr('### 决策摘要时间线'),
                "",
                tr('按 LLM controller 的实际推理步骤呈现每步决策节点 (决策依据 → 动作 → 结果 → 发现/假设影响)。'),
                tr('证据 id 与下文「关键证据」「候选假设评估」可交叉验证。'),
                "",
            ]
            for c in ordered:
                body = (c.claim_text or "").strip()
                if c.linked_evidence_ids:
                    body += tr('\n关联证据: ') + ", ".join(c.linked_evidence_ids[:5])
                lines.append("- " + body.replace("\n", "  \n  "))
            lines.append("")
        if react_msgs:
            # 每步一个 <details>; 外层再包一个总折叠 (expert-log) —— 几十步的原文
            # 默认收起, 不把报告主叙事推到两屏之外 (前端修改建议 反馈 2026-07-12)。
            step_blocks: list[str] = []
            for msg in react_msgs:
                payload = msg_payload(msg)
                thought = bare_ev_refs(str(payload.get("thought") or "").strip())
                if not thought:
                    continue
                status = str(payload.get("observation_status") or "?")
                step_blocks += [
                    '<details markdown="1">',
                    f"<summary>Step {msg_step(msg)} · {action_label(payload, msg)} · {status}</summary>",
                    "",
                    thought,
                    "",
                    "</details>",
                    "",
                ]
            if step_blocks:
                n_steps = sum(1 for b in step_blocks if b.startswith("<details"))
                lines += [
                    tr('### 完整专家分析记录'),
                    "",
                    tr('以下为各步骤 LLM 分析依据的完整原文 (未经改写, 供审计与专家复核)。'),
                    "",
                    '<details markdown="1" class="expert-log">',
                    tr('<summary>展开完整记录 · {_0} steps (默认折叠)</summary>').format(_0=(n_steps)),
                    "",
                    *step_blocks,
                    "</details>",
                    "",
                ]
        return "\n".join(lines).strip()

    @staticmethod
    def _render_envelope_multiband(context: dict[str, Any]) -> str:
        """渲染包络谱多频带交叉验证段落 (确定性, 仅读聚合 evidence 的事实字段)。

        - 有聚合且某 reference 跨 ≥2 带: 写"跨带稳定"措辞;
        - 有聚合但全部仅单带, 或无聚合但有 envelope 证据: 写单带候选措辞;
        - 始终附 limitations 与未匹配但稳定的峰 (替代解释)。
        返回空串表示本 section 不涉及包络多带 (无 envelope 证据)。
        """
        all_ev = context.get("evidence") or []
        agg = next(
            (e for e in all_ev if e and e.get("evidence_type") == "envelope_multiband_consistency"),
            None,
        )
        has_envelope = any(
            e and e.get("evidence_type") in {"envelope_periodic_impulse", "squared_envelope_periodic_impulse"}
            for e in all_ev
        )
        if agg is None and not has_envelope:
            return ""

        lines: list[str] = [tr('**包络谱频带验证**')]
        if agg is None:
            lines.append(
                tr('当前包络谱证据来自单一解调带, 该峰可能受选带影响, 结论按候选处理 (未生成多频带交叉验证聚合证据)。')
            )
            return "\n".join(lines)

        obs = agg.get("observed") or {}
        total = obs.get("total_band_count")
        stable = [
            r for r in (obs.get("stable_matched_references") or [])
            if isinstance(r, dict) and (r.get("band_count") or 0) >= 2
        ]
        if stable:
            for r in stable[:5]:
                peaks_txt = ", ".join(f"{v:g}" for v in (r.get("observed_peaks_hz") or []))
                mre = r.get("max_relative_error")
                mre_txt = tr(', 最大相对误差 {_0:.1%}').format(_0=(mre)) if isinstance(mre, (int, float)) else ""
                lines.append(
                    tr('- 包络谱多频带交叉验证显示 `{_0}` 附近成分在 {_1}/{_2} 个解调带中重复出现(实测峰 {_3} Hz{_4}), 提示该调制成分稳定存在。').format(_0=(r.get('reference')), _1=(r.get('band_count')), _2=(total), _3=(peaks_txt), _4=(mre_txt))
                )
                # D4: 竞争标签必须随 stable reference 一起呈现 —— 跨带复现只证明峰存在,
                # 不证明标签正确 (7.30Hz→planet 实为 3×carrier 的洗白教训)。
                ambiguous = r.get("ambiguous_with") or []
                if ambiguous:
                    lines.append(
                        tr('  - ⚠️ 同容差竞争标签: {_0} —— 该匹配存在歧义, 不得单独作为主定位证据。').format(_0=(', '.join((str(a) for a in ambiguous))))
                    )
                sk = r.get("min_sk_best_score")
                if isinstance(sk, (int, float)) and sk < 3.0:
                    lines.append(
                        tr('  - 但相关频带最低 SK best_score≈{_0:.2f}(弱冲击), 跨带稳定仅支持「调制存在」, 不足以排他定位构件。').format(_0=(sk))
                    )
        else:
            lines.append(
                tr('包络谱多频带交叉验证(共 {_0} 个解调带)未发现任一理论参考跨 ≥2 带稳定出现, 各峰受选带影响, 结论按候选处理。').format(_0=(total))
            )

        unmatched = obs.get("dominant_unmatched_peaks") or []
        cross_band_unmatched = [u for u in unmatched if isinstance(u, dict) and (u.get("band_count") or 0) >= 2]
        if cross_band_unmatched:
            txt = ", ".join(
                tr('{_0} Hz(出现于 {_1} 带)').format(_0=(u.get('frequency_hz')), _1=(u.get('band_count')))
                for u in cross_band_unmatched[:3]
            )
            lines.append(
                tr('- 跨带稳定但未匹配理论参考的峰: {_0}; 应保留替代解释(载波/轴系机械调制、载荷波动、结构频率等), 不强行归故障。').format(_0=(txt))
            )
        # D3: 未匹配但成等间距谐波列的峰族 —— 参照覆盖外真实故障族的典型形态, 整列上报。
        for fam in (obs.get("unmatched_families") or [])[:3]:
            if not isinstance(fam, dict):
                continue
            lines.append(
                tr('- ⚠️ 未匹配谐波列: 基频 {_0} Hz, 谐波 {_1} (峰 {_2}), 跨 {_3} 带 —— 等间距列强烈提示存在参照集未覆盖的周期调制源, 应人工核对该基频的运动学归属。').format(_0=(fam.get('base_hz')), _1=(fam.get('harmonics_found')), _2=(fam.get('frequencies_hz')), _3=(fam.get('band_count')))
            )

        for lim in obs.get("limitations") or []:
            lines.append(tr('- 局限: {_0}').format(_0=(lim)))
        return "\n".join(lines)

    def build_key_evidence(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        evidence = context.get("key_evidence") or []
        multiband_block = self._render_envelope_multiband(context)
        if not evidence:
            return multiband_block or tr('未提取到关键证据。')
        lines: list[str] = []
        if multiband_block:
            lines.append(multiband_block)
            lines.append("")
        for ev in evidence:
            if not ev:
                continue
            lines.append(
                f"- {ev.get('evidence_type', '')}（method={ev.get('method', '')}, "
                f"id={ev.get('evidence_id', '')}）"
            )
            observed = ev.get("observed") or {}
            if isinstance(observed, dict):
                if observed.get("matched_count") is not None and observed.get("unique_reference_count") is not None:
                    lines.append(
                        tr('  - 峰匹配：候选峰命中数 {_0}，独立理论参考命中数 {_1}。').format(_0=(observed.get('matched_count')), _1=(observed.get('unique_reference_count')))
                    )
                    grouped = observed.get("grouped_matches") or []
                    if grouped:
                        top_groups = [
                            tr('{_0}: {_1} 个相邻峰').format(_0=(g.get('reference')), _1=(g.get('count')))
                            for g in grouped[:3]
                            if isinstance(g, dict)
                        ]
                        if top_groups:
                            lines.append(tr('  - 聚合结果：{_0}。').format(_0=('; '.join(top_groups))))
                if observed.get("evidence_quality") in {"weak", "candidate"}:
                    lines.append(tr('  - 证据质量：{_0}，仅按候选边带/疑似调制解读。').format(_0=(observed.get('evidence_quality'))))
                if observed.get("frequency_resolution_quality") in {"coarse", "insufficient"}:
                    lines.append(
                        tr('  - 分辨率限制：{_0} Hz，质量 {_1}。').format(_0=(observed.get('frequency_resolution_hz')), _1=(observed.get('frequency_resolution_quality')))
                    )
            supports = _stringify(ev.get("supports") or [])
            if supports:
                lines.append(tr('  - 支持：{_0}').format(_0=(', '.join(supports))))
            refutes = _stringify(ev.get("refutes") or [])
            if refutes:
                lines.append(tr('  - 反对：{_0}').format(_0=(', '.join(refutes))))
        return "\n".join(lines)

    def build_hypothesis_assessment(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        top = context.get("top_hypotheses") or []
        if not top:
            return tr('未生成假设。')
        lines: list[str] = []
        for hyp in top:
            if not hyp:
                continue
            lines.append(
                f"- {hyp.get('name', '')}（{hyp.get('confidence_level', 'unknown')}，"
                f"score={float(hyp.get('current_score', 0.0)):.2f}）"
            )
            for assumption in hyp.get("assumptions", []) or []:
                lines.append(tr('  - 假设：{_0}').format(_0=(assumption)))
            for missing in hyp.get("missing_evidence", []) or []:
                lines.append(tr('  - 缺失证据：{_0}').format(_0=(missing)))
        return "\n".join(lines)

    _MATRIX_BADGE_LABEL = {
        "member_discrimination": "成员判别",
        "m7_low_impulsiveness_cap": "M7低冲击cap",
        "b1_member_localizer_uncapped": "B1成员峰解cap",
        "e1_family_localizer": "E1族定位",
        "e2_family_completeness_exempt": "E2族豁免",
    }

    # 峰/族语义类别 → 中文短签 (kind 由 reasoning.hypothesis_evidence_map._peak_kind 判定)。
    _MATRIX_KIND_TAG = {
        "member_line_sun": "成员线",
        "member_line_planet": "成员线",
        "member_line_ring": "成员线",
        "ring_line_degenerate": "简并·需佐证",
        "geo_fingerprint": "几何指纹",
        "combo_tone": "组合音",
        "carrier_family": "载波系",
    }

    @staticmethod
    def _matrix_summary_text(summary: dict[str, Any]) -> str:
        """证据卡 summary → 一行关键观测（供矩阵表格单元格）。"""
        kind_tag = ReportSectionBuilder._MATRIX_KIND_TAG
        parts: list[str] = []
        band = summary.get("band")
        if isinstance(band, (list, tuple)) and len(band) == 2:
            role = f" ({summary['band_role']})" if summary.get("band_role") else ""
            parts.append(tr('带 {_0:.0f}–{_1:.0f}Hz{_2}').format(_0=(band[0]), _1=(band[1]), _2=(role)))
        for p in (summary.get("matched_peaks") or [])[:2]:
            err = f", err {p['err'] * 100:.3f}%" if isinstance(p.get("err"), (int, float)) else ""
            tag = tr(kind_tag.get(str(p.get("kind") or ""), ""))
            tag_txt = f"[{tag}]" if tag else ""
            parts.append(f"{p['hz']:.2f}Hz→{p['ref']}{tag_txt}{err}")
        for f in (summary.get("families") or [])[:1]:
            shape = f",{f['shape']}" if f.get("shape") else ""
            parts.append(tr('族 {_0}(完整度{_1}{_2})').format(_0=(f['name']), _1=(f['completeness']), _2=(shape)))
        for k, v in (summary.get("metrics") or {}).items():
            parts.append(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}")
        return "; ".join(parts) if parts else "—"

    @classmethod
    def _matrix_card_rows(cls, cards: list[dict[str, Any]], sign: str) -> list[str]:
        rows: list[str] = []
        for c in cards:
            weight = c.get("edge_weight")
            weight_txt = f"{sign}{weight:.3f}" if isinstance(weight, (int, float)) else "—"
            obs = cls._matrix_summary_text(c.get("summary") or {}).replace("|", "/")
            rationale = str(c.get("edge_rationale") or "—").replace("|", "/")
            if len(rationale) > 90:
                rationale = rationale[:88] + "…"
            rows.append(
                f"| {c.get('method', '')} | {c.get('evidence_type', '')} | {weight_txt} | {obs} | {rationale} |"
            )
        return rows

    def build_hypothesis_evidence_matrix(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        """方案 B (故障可解释性证据链.md §2.3): 按假设纵切的证据链矩阵。

        每假设一个 ``<details markdown="1">`` 折叠块 (HTML 报告可点击展开, top1 默认
        展开; DOCX/PDF 剥标签降级为分组文本)。数据 = context["hypothesis_evidence_map"]
        (report_context_builder 经 assemble_hypothesis_evidence_map 组装, 与前端
        /evidence-map 端点同口径)。本节为结构化审计视图, 不产 claim。
        """
        emap = context.get("hypothesis_evidence_map") or {}
        entries = emap.get("hypotheses") or []
        if not entries:
            return tr('证据链矩阵数据不可用（context 缺 hypothesis_evidence_map，可能为旧版本报告重渲染）。')
        shown = [e for e in entries if (e.get("supporting") or e.get("contradicting"))][:8]
        if not shown:
            shown = entries[:5]
        lines: list[str] = [
            tr('按假设纵切呈现证据链：每个候选假设的支持/反证证据、边强度（评分实际采用的映射后强度）、路由理由与分数分解。点击假设行展开/收起（导出为 DOCX/PDF 时为静态分组文本）。'),
            "",
        ]
        for i, e in enumerate(shown):
            open_attr = " open" if i == 0 else ""
            badges = " · ".join(
                f"{tr(self._MATRIX_BADGE_LABEL.get(b['key'], b['key']))}={b['value']}"
                for b in (e.get("badges") or [])
            )
            badge_txt = f" ｜ {badges}" if badges else ""
            score = e.get("current_score")
            score_txt = f"{score:.3f}" if isinstance(score, (int, float)) else "?"
            lines.append(f'<details markdown="1"{open_attr}>')
            lines.append(
                f"<summary><strong>{e.get('name')}</strong> — score {score_txt} · "
                f"{e.get('confidence_level', 'unknown')}{badge_txt}</summary>"
            )
            lines.append("")
            b = e.get("breakdown") or {}
            if b:
                def _n(key: str) -> float:
                    v = b.get(key)
                    return float(v) if isinstance(v, (int, float)) else 0.0

                waterfall = (
                    tr('分数分解：prior {_0:.3f} + support {_1:.3f} − contradiction {_2:.3f} − missing {_3:.3f} + bonus {_4:.3f} → **{_5:.3f}** (deterministic)').format(_0=(_n('prior')), _1=(_n('support_sum')), _2=(_n('contradiction_penalty')), _3=(_n('missing_penalty')), _4=(_n('consistency_bonus')), _5=(_n('deterministic_score')))
                )
                llm_delta = b.get("llm_delta")
                if isinstance(llm_delta, (int, float)) and llm_delta != 0:
                    waterfall += f" + {llm_delta:.3f} (llm)"
                lines.append(waterfall)
                lines.append("")
            supporting = e.get("supporting") or []
            contradicting = e.get("contradicting") or []
            if supporting:
                lines.append(tr('**支持证据（{_0} 条）**').format(_0=(len(supporting))))
                lines.append("")
                lines.append(tr('| 方法 | 证据类型 | 强度 | 关键观测 | 路由理由 |'))
                lines.append("| --- | --- | --- | --- | --- |")
                lines.extend(self._matrix_card_rows(supporting, "+"))
                lines.append("")
            else:
                lines.append(tr('支持证据：无 — 该假设当前仅由先验支撑。'))
                lines.append("")
            if contradicting:
                lines.append(tr('**反证（{_0} 条）**').format(_0=(len(contradicting))))
                lines.append("")
                lines.append(tr('| 方法 | 证据类型 | 强度 | 关键观测 | 路由理由 |'))
                lines.append("| --- | --- | --- | --- | --- |")
                lines.extend(self._matrix_card_rows(contradicting, "−"))
                lines.append("")
            else:
                lines.append(tr('反证：0 条 — 无确定性证据反驳该假设。'))
                lines.append("")
            lines.append("</details>")
            lines.append("")
        hidden = len(entries) - len(shown)
        if hidden > 0:
            lines.append(tr('（其余 {_0} 个假设当前无支持/反证证据，仅先验在场，已省略。）').format(_0=(hidden)))
        return "\n".join(lines)

    def build_critique_and_alternatives(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        contradictions = context.get("contradictions") or []
        alternatives_collected: list[str] = []
        for h in context.get("top_hypotheses") or []:
            for alt in h.get("alternative_explanations", []) or []:
                alternatives_collected.append(f"{h.get('name','')} → {alt}")
        if not contradictions and not alternatives_collected:
            return tr('暂无反证或替代解释。')
        lines: list[str] = []
        if contradictions:
            lines.append(tr('反证：'))
            for ctr in contradictions:
                lines.append(f"- [{ctr.get('severity', '')}] {ctr.get('message', '')}")
        if alternatives_collected:
            lines.append(tr('替代解释：'))
            for alt in alternatives_collected:
                lines.append(f"- {alt}")
        return "\n".join(lines)

    def build_knowledge_grounding(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        rag_claims = context.get("rag_claims") or []
        if not rag_claims:
            return tr('未检索到文献或案例依据。')
        lines: list[str] = []
        for rc in rag_claims:
            if not rc:
                continue
            lines.append(
                f"- [{rc.get('claim_type', '')}] {rc.get('claim_text', '')}"
            )
        return "\n".join(lines)

    _LOCAL_FAULT_NAMES = {
        "sun_gear_local_fault",
        "ring_gear_local_fault",
        "planet_gear_local_fault",
        "planet_bearing_fault",
    }

    @classmethod
    def _suspected_followup_state(cls, context: dict[str, Any]) -> list[dict[str, Any]]:
        """E5/K1(a): 与 finalize 闸同条件判定 suspected_requires_followup。

        任一局部故障假设特征族命中但证据不足以确诊 (score∈[0.35,0.60) 或被 M7 cap
        压制), 且无已确诊 (score≥0.60 且 high) 的局部故障 → 返回嫌疑清单。
        """
        hyps = context.get("top_hypotheses") or []
        suspects: list[dict[str, Any]] = []
        confirmed = False
        for h in hyps:
            if not isinstance(h, dict) or h.get("name") not in cls._LOCAL_FAULT_NAMES:
                continue
            try:
                score = float(h.get("current_score") or 0.0)
            except (TypeError, ValueError):
                continue
            if score >= 0.60 and h.get("confidence_level") == "high":
                confirmed = True
            capped = bool((h.get("score_breakdown") or {}).get("m7_low_impulsiveness_cap"))
            if (h.get("supporting_evidence_ids") or []) and (0.35 <= score < 0.60 or capped):
                suspects.append(h)
        return [] if confirmed else suspects

    def build_conclusion(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        # conclusion section 也把 verdict 塞 content_json (executive_summary 缺时兜底)
        top = (context.get("top_hypotheses") or [None])
        leader = top[0]
        suspects = self._suspected_followup_state(context)
        # P1-2.1 (故障诊断分析优化.md): top1-top2 分差 < 0.15 (finalize 判别阈值) 时,
        # 主结论强制 top-k 并列 —— 分差低于可判别阈值不得输出单一结论句式
        # (S1=0.029 / S4=0.080 / S5=0.097 均以单一结论过闸的教训)。
        competing: list[dict[str, Any]] = []
        if leader is not None and len(top) >= 2:
            try:
                lead_score = float(leader.get("current_score") or 0.0)
                for h in top[:3]:
                    if not isinstance(h, dict):
                        continue
                    score = float(h.get("current_score") or 0.0)
                    if lead_score - score < 0.15:
                        competing.append(h)
            except (TypeError, ValueError):
                competing = []
            if len(competing) < 2:
                competing = []
        if leader:
            display_name = leader.get("name") or leader.get("description", tr('首要假设'))
            section.content_json = {
                **(section.content_json or {}),
                "top_hypothesis": display_name,
                "confidence": leader.get("confidence_level", "unknown"),
                # severity 回退 context.auto_severity (确定性计算, 见 context builder)。
                "severity": leader.get("severity")
                or leader.get("severity_level")
                or (context.get("auto_severity") or {}).get("severity")
                or "unknown",
                # E5: 结论状态进结构化字段 —— "倾向 vs 证实"的区分从文风约定变成字段 (K1)。
                "conclusion_status": "suspected_requires_followup" if (suspects or competing) else "diagnosed",
                # P1-2.1: 竞争假设并列进结构化字段, 供导出/前端渲染。
                "undiscriminated_top_k": [
                    {
                        "name": h.get("name"),
                        "score": h.get("current_score"),
                        "confidence_level": h.get("confidence_level"),
                    }
                    for h in competing
                ],
            }
        lines: list[str] = []
        # 严重度依据 (确定性): severity_calibrator 的分档与驱动因子, 让 SEVERITY
        # 徽章可解释 (2026-07-15: 修复徽章恒 unknown 的取值链路时一并补充)。
        auto_sev = context.get("auto_severity") or {}
        if auto_sev.get("severity") and auto_sev.get("severity") not in {"unknown"}:
            drivers = ", ".join(str(d) for d in (auto_sev.get("drivers") or [])[:4])
            lines.append(
                tr('严重度（确定性评估）: **{_0}**').format(_0=(auto_sev['severity']))
                + (tr(' — 驱动因子: {_0}').format(_0=(drivers)) if drivers else "")
            )
            lines.append("")
        if competing:
            lines.append(
                tr('**结论形态: 竞争假设并列 (top-k)** —— 首选与次选假设分差低于可判别阈值 0.15, 当前证据不足以在下列假设间排他定位, 不构成单一结论:')
            )
            for h in competing:
                try:
                    score_txt = f"{float(h.get('current_score') or 0.0):.3f}"
                except (TypeError, ValueError):
                    score_txt = "?"
                lines.append(
                    tr('- {_0} (score={_1}, 置信 {_2})').format(_0=(h.get('name')), _1=(score_txt), _2=(h.get('confidence_level', 'unknown')))
                )
            lines.append("")
        if claims:
            lines.extend(f"- {c.claim_text}" for c in claims)
        else:
            lines.append(tr('暂无结论性 claim。'))
        # K1(a): suspected_requires_followup 状态下强制生成"缺失判别证据"小节
        # (数据 = 嫌疑假设的 missing_evidence + 反证记录 + 固定补测清单)。
        if suspects:
            lines.append("")
            lines.append(tr('**结论状态: suspected_requires_followup (疑似局部故障, 需补测确认)**'))
            lines.append(
                tr('以下局部故障假设的特征频率族已命中, 但证据不足以确诊 —— 按 E5 漏报升级路径, 本状态下不得输出"良性/无明确故障"结论 (对裂纹类故障, 漏报比过报危险):')
            )
            for h in suspects[:3]:
                try:
                    score_txt = f"{float(h.get('current_score') or 0.0):.2f}"
                except (TypeError, ValueError):
                    score_txt = "?"
                lines.append(tr('- {_0} (score={_1}, 置信 {_2})').format(_0=(h.get('name')), _1=(score_txt), _2=(h.get('confidence_level', 'unknown'))))
            lines.append("")
            lines.append(tr('**缺失判别证据**:'))
            emitted = 0
            for h in suspects[:3]:
                for missing in (h.get("missing_evidence") or [])[:3]:
                    lines.append(f"- {h.get('name')}: {missing}")
                    emitted += 1
            for ctr in (context.get("contradictions") or [])[:3]:
                msg = ctr.get("message") if isinstance(ctr, dict) else None
                if msg:
                    lines.append(tr('- 反证/缺口: {_0}').format(_0=(msg)))
                    emitted += 1
            if emitted == 0:
                lines.append(tr('- 缺少支持排他定位的独立域证据 (阶次/TSA/多带包络交叉)。'))
            lines.append("")
            lines.append(tr('**补测清单**:'))
            lines.append(tr('- 安装转速计/键相传感器 (消除 tacholess TSA 相位漂移, 解锁阶次/TSA 独立定位域)'))
            lines.append(tr('- 增加测点 (齿圈径向多位置) 做传递路径对照'))
            lines.append(tr('- 采集升降速工况段做阶次域交叉验证'))
        return "\n".join(lines)

    def build_recommendations(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        if not claims:
            return tr('暂无推荐。')
        bucket: dict[str, list[str]] = {"level1_analysis": [], "level2_inspection": [], "level3_maintenance": []}
        for c in claims:
            level = c.recommendation_level or "level1_analysis"
            bucket.setdefault(level, []).append(c.claim_text)
        lines: list[str] = []
        if bucket["level1_analysis"]:
            lines.append(tr('Level 1：分析建议'))
            for t in bucket["level1_analysis"]:
                lines.append(f"- {t}")
        if bucket["level2_inspection"]:
            lines.append(tr('Level 2：检查建议'))
            for t in bucket["level2_inspection"]:
                lines.append(f"- {t}")
        if bucket["level3_maintenance"]:
            lines.append(tr('Level 3：维护建议（需人工复核签署）'))
            for t in bucket["level3_maintenance"]:
                lines.append(f"- {t}")
        return "\n".join(lines)

    def build_limitations(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        if not claims:
            return tr('未识别明确的局限性。')
        return "\n".join([f"- {c.claim_text}" for c in claims])

    def build_appendix_tool_trace(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        steps = context.get("agent_steps") or []
        tool_calls = context.get("tool_calls") or []
        if not steps and not tool_calls:
            return tr('无工具轨迹记录。')
        lines: list[str] = [tr('| 步骤 | Skill | 状态 |'), "|---|---|---|"]
        for step in steps:
            if not step:
                continue
            lines.append(
                f"| {step.get('step_index','?')} | {step.get('tool_call_id','')} | {step.get('status','')} |"
            )
        if tool_calls and not steps:
            for tc in tool_calls:
                if not tc:
                    continue
                lines.append(
                    f"| - | {tc.get('skill_name','')} | {tc.get('status','')} |"
                )
        return "\n".join(lines)

    def build_appendix_peak_tables(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        peak_tables = context.get("peak_tables") or []
        if not peak_tables:
            return tr('无峰值表。')
        lines: list[str] = []
        for pt in peak_tables:
            if not pt:
                continue
            lines.append(f"- {pt.get('peak_table_id','')}（x_unit={pt.get('x_unit','')}）")
        return "\n".join(lines)

    def build_appendix_artifacts(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        artifacts = context.get("artifacts") or []
        if not artifacts:
            return tr('无附属文件。')
        lines: list[str] = []
        for art in artifacts:
            if not art:
                continue
            lines.append(
                f"- {art.get('artifact_type','artifact')}: {art.get('uri','')} (id={art.get('artifact_id','')})"
            )
        return "\n".join(lines)

    def build_appendix_citations(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        citations = context.get("citations") or []
        if not citations:
            return tr('无引用来源。')
        lines: list[str] = []
        for cit in citations:
            if not cit:
                continue
            title = cit.get("title") or ""
            authors = ", ".join(cit.get("authors") or [])
            year = cit.get("year") or ""
            lines.append(f"- {authors} ({year}) {title} [{cit.get('citation_id','')}]")
        return "\n".join(lines)

    def build_generic(
        self, section: ReportSection, context: dict[str, Any], claims: list[ReportClaim]
    ) -> str:
        if not claims:
            return ""
        return "\n".join([f"- {c.claim_text}" for c in claims])
