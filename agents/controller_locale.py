"""English views of known controller messages; raw model/source text stays intact."""
from __future__ import annotations

import re
from string import Formatter
from typing import Any


TEMPLATES = [
    ("finalize 前必须先成功调用 generate_report 至少 1 次. 请先调 generate_report(report_type='default_diagnosis_report', language='{language}'), 看 issues 反推是否补 query_rag / note_finding, 然后再 finalize.",
     "Before finalize, call generate_report successfully at least once. Call generate_report(report_type='default_diagnosis_report', language='{language}'), review issues and add query_rag / note_finding if needed, then finalize."),
    ("P2 报告冻结闸: generate_report 之后又成功执行了 {count} 次 skill ({skills}), 假设分数可能已变化, 报告内容与 DB 终态脱节。请重新调 generate_report 刷新报告后再 finalize。",
     "P2 report consistency gate: {count} successful skill calls ({skills}) occurred after generate_report. Hypothesis scores may have changed. Call generate_report again to align the report with the current database state before finalize."),
    ("top-2 假设分差 {gap} < 0.15 ({first} vs {second}), 属竞争性假设。finalize 需附 discriminating_evidence_ids (至少 1 条'支持 top-1 且不支持 top-2'的 EV_ id); 若拿不出判别证据, 应在 reasoning 中明确写'当前证据不可判别, 建议补测 X', 并把 confidence 降到 medium 以下再 finalize。可先 run_critic 找判别缺口。",
     "The top-2 score gap is {gap} < 0.15 ({first} vs {second}); these are competing hypotheses. finalize requires discriminating_evidence_ids (at least 1 EV_ id supporting top-1 without supporting top-2). If unavailable, explicitly state that current evidence cannot distinguish the candidates and specify additional measurements; use confidence medium or lower. run_critic can identify discrimination gaps."),
    ("P1-2 一致性闸: 存在未解调的冲击带 [{bands}] —— 平滑/良性类结论 ({top}) 与信号可测冲击性矛盾 (S5 事故形态: 平滑偏心产生不了 K≥4.5 的高频冲击)。请先对上述频带调 envelope_spectrum 并对照成员特征线, 再重新评估 top hypothesis。",
     "P1-2 consistency gate: impulsive bands [{bands}] have not been demodulated. The smooth/benign conclusion ({top}) conflicts with measured impulsiveness (S5 failure pattern: smooth eccentricity cannot explain high-frequency impacts with K≥4.5). Run envelope_spectrum on these bands and compare member-specific frequencies before reassessing the top hypothesis."),
    ("P1-2 一致性闸: 局部故障结论 ({top}) 缺成员唯一线证据 (member_discrimination=absent) —— planet_pass(N·fc)/fc 谐波等退化线不能定位成员。请补成员唯一频率证据 (planet←f_pspin/2f_pspin, sun←f_srel 族, ring←N·fc+相位佐证), 或改选 carrier_modulation_only / top-k 并列不可判别结论。",
     "P1-2 consistency gate: local-fault conclusion ({top}) lacks member-specific evidence (member_discrimination=absent). Degenerate lines such as planet_pass(N·fc)/fc harmonics cannot localize a member. Obtain member-specific evidence (planet←f_pspin/2f_pspin, sun←f_srel family, ring←N·fc+phase corroboration), or use carrier_modulation_only / an unresolved top-k conclusion."),
    ("P1-2 一致性闸: 局部故障结论 ({top}) 但全频段无冲击带 (impulsiveness_coverage_check 未报 K≥4.5 带) —— 局部故障应产生共振带冲击。confidence 不得为 high; 降到 medium 以下并接受 suspected_requires_followup, 或补冲击性证据。",
     "P1-2 consistency gate: local-fault conclusion ({top}) has no impulsive band (impulsiveness_coverage_check reported no K≥4.5 band). A local fault should produce resonance-band impacts. confidence cannot be high; use medium or lower with suspected_requires_followup, or obtain impulsiveness evidence."),
    ("E5 漏报升级闸: 局部故障假设 {hypotheses} 的特征频率族已命中但证据不足以确诊 —— 禁止收敛到'良性/无明确故障'结论 ({top})。请把 top_hypothesis 改为最强嫌疑局部故障并接受 suspected_requires_followup 状态 (系统自动附补测清单), 或先补判别证据 (阶次域/多带包络/边带规则) 再 finalize。(若 carrier 支持强且全场无成员唯一线/冲击带, 误报闸会自动放行良性结论。)",
     "E5 missed-fault escalation gate: local-fault hypotheses {hypotheses} have characteristic-frequency matches but insufficient evidence for confirmation. A benign/no-clear-fault conclusion ({top}) is not permitted. Select the strongest suspected local fault with suspected_requires_followup and the required follow-ups, or obtain discriminating evidence (order domain / multiband envelope / sideband rules) before finalize. Strong carrier support with no member-specific line or impulsive band permits the benign exception."),
    ("你选择的 top={top}, 但 deterministic 规则评分 top={rule_top} (完整排序见 rule_top_3). 如果你之前没调过 run_critic, 现在已经太晚 (主循环命中 finalize 立即停).",
     "Selected top={top}, while deterministic scoring ranks top={rule_top} (see rule_top_3). run_critic can no longer be called after finalize, which stops the loop."),
    ("reasoning 引用了 {tool} 但本 session 内 0 次调用",
     "reasoning references {tool}, but this session contains 0 calls to that tool"),
    ("reasoning 引用 score={quoted}, 但真值={actual} (偏差 {difference} 超阈值 0.10)",
     "reasoning quotes score={quoted}, while the calibrated value is {actual} (difference {difference} exceeds 0.10)"),
    ("检测到 reasoning 中存在可能的工具/数值幻觉: {details}. 已记录但不阻塞 finalize.",
     "Possible unsupported tool/numerical statements in reasoning: {details}. Recorded for audit without blocking finalize."),
    ("检测到 contradiction: '{rule}' (severity={severity}). 建议 update_hypothesis 调低被影响假设; source_chunk_ids 可填 ['{id}'] 或相关 EV_/TC_ anchor. 只有需要外部知识解释时再 query_rag.",
     "Detected contradiction: '{rule}' (severity={severity}). Consider reducing affected hypotheses with update_hypothesis; source_chunk_ids may include ['{id}'] or related EV_/TC_ anchors. Use query_rag when external knowledge is needed."),
    ("检测到 alternative_cause: '{cause}' (plausibility={score}). 若你想反证它, 可调: update_hypothesis(name='{name}', delta=-0.10~-0.20, reason='<引用前序 evidence/RAG 说明为什么不是这个>', source_chunk_ids=['{id}', '<前序 EV_/TC_ 或 RAG anchor>']). critique_id 可作 source_chunk_ids 的有效锚点 (验证只检查非空字符串).",
     "Detected alternative_cause: '{cause}' (plausibility={score}). To challenge it, consider update_hypothesis(name='{name}', delta=-0.10~-0.20, reason='<cite prior evidence/RAG explaining the counterargument>', source_chunk_ids=['{id}', '<prior EV_/TC_ or RAG anchor>']). critique_id is a valid source_chunk_ids anchor (validated as a nonempty string)."),
    ("以下 source_chunk_ids 没匹配到任何已知 anchor 也没在 rag_claims 表里: {ids}. 调分已接受 (软校验), 但报告生成时这些引用会被 FaithfulnessChecker 标 unverified. 推荐用真实 EV_/TC_ anchor、query_rag 返回的 rag_claim_anchor 或 run_critic 的 critique_id.",
     "These source_chunk_ids match no known anchor or rag_claims record: {ids}. The adjustment was accepted under soft validation, but FaithfulnessChecker will mark these references unverified. Use actual EV_/TC_ anchors, the rag_claim_anchor from query_rag, or the critique_id from run_critic."),
]

EXACT = {
    "安装转速计/键相传感器 (消除 tacholess TSA 相位漂移, 解锁阶次/TSA 独立定位域)": "Install a tachometer/keyphasor to eliminate tacholess TSA phase drift and enable independent order/TSA localization.",
    "增加测点 (齿圈径向多位置) 做传递路径对照": "Add measurement locations at several radial positions around the ring gear to compare transmission paths.",
    "采集升降速工况段做阶次域交叉验证": "Acquire run-up/coast-down data for cross-validation in the order domain.",
    "llm_delta=0 + 确定性分数接近 ≠ 证据弱; 正确表述: '确定性证据不足以区分 top-N, 需补判别证据'。LLM delta 只用于有 RAG_CLAIM/成员峰 anchor 的修正 (deterministic-first)。": "llm_delta=0 with close deterministic scores does not mean weak evidence. State that deterministic evidence cannot distinguish top-N and additional discriminating evidence is needed. LLM delta is reserved for adjustments grounded in RAG_CLAIM/member-peak anchors (deterministic-first).",
    "E5: 结论状态 = suspected_requires_followup (局部故障特征族命中但证据不足以确诊). 报告将强制附'缺失判别证据 + 补测清单'小节. 注意 (K2): 这不是'证据弱', 正确表述是'确定性证据不足以区分, 需补判别证据'.": "E5: conclusion_status = suspected_requires_followup (local-fault feature families matched, but confirmation requires more evidence). The report will include missing discriminating evidence and required follow-ups. K2: state that deterministic evidence cannot distinguish the candidates and more discriminating evidence is needed; do not describe this as weak evidence.",
    "最终报告仍存在 grounding gap / unverified citation. 下次 session 应针对未验证 claim 或争议证据按需 query_rag, 不需要按固定次数配额提问.": "The final report still contains a grounding gap / unverified citation. In the next session, use query_rag as needed for unverified claims or disputed evidence; no fixed query quota is required.",
    "你刚反证了一个假设, 可考虑 read_blackboard 看新排序": "A hypothesis has just received counterevidence; consider read_blackboard to inspect the updated ranking",
    "此假设已达 high 阈值 (>=0.70), **强烈建议** finalize 前 run_critic 看反证 + assess_confidence 校准, 避免过度解释": "This hypothesis reached the high threshold (>=0.70). Before finalize, run_critic and assess_confidence are strongly recommended to check counterevidence and avoid overinterpretation",
    "此假设已达 medium 阈值 (>=0.40), finalize 前建议 run_critic 看反证 + assess_confidence 校准 confidence": "This hypothesis reached the medium threshold (>=0.40). Before finalize, consider run_critic and assess_confidence to check counterevidence and calibrate confidence",
    "本次 critic 无 contradictions / alternative_causes / overclaim_warnings — 当前假设盘较干净, 可继续推进或考虑 finalize. assess_confidence 可帮你校准 confidence.": "The critic found no contradictions / alternative_causes / overclaim_warnings. Continue the investigation or consider finalize; assess_confidence can calibrate confidence.",
    "missing 'tool_call_id' (或给 skill_name 由系统解析)": "missing 'tool_call_id' (alternatively provide skill_name for automatic resolution)",
    "available 列出了本 session 有 offload 数组的 tool_call, 换其中一个 tool_call_id 或 skill 名.": "available lists this session's tool calls with offloaded arrays; select a listed tool_call_id or skill name.",
    "只有产出大数组 (envelope/psd/rule_checker/recon) 的 tool_call 才有 offload 文件. available 列出了本 session 可用的 tool_call_id + skill 名, 换一个重试即可.": "Only tool calls producing large arrays (envelope/psd/rule_checker/recon) have offload files. Select a tool_call_id or skill name from available and retry.",
    "evidence_id 来自 read_blackboard.evidences 或历史 call_skill 的 evidence_ids.": "Use an evidence_id from read_blackboard.evidences or a previous call_skill result.",
    "调用 peak_to_theory_matcher / gmf_sideband_detector / envelope_spectrum 时会自动构建, 无需手动跑 ContextAgent": "The reference is built automatically when peak_to_theory_matcher / gmf_sideband_detector / envelope_spectrum runs; no manual ContextAgent call is needed.",
    "asset 不存在, 无法取齿轮配置": "The asset does not exist; gear configuration is unavailable.",
    "gear_config 缺齿数或固定/输入件, solve_simple_planetary 会失败": "gear_config lacks tooth counts or fixed/input members; solve_simple_planetary cannot run.",
    "nominal_speed 缺失 (signal 与 asset 都没有), 无法解出绝对频率 (Hz)": "nominal_speed is absent from both signal and asset; absolute frequencies (Hz) cannot be calculated.",
    "齿数/拓扑/转速齐备 —— 依赖理论参照的 skill 一调用即自动建好": "Tooth counts, topology and speed are available; a skill requiring the theoretical reference will build it automatically.",
    "ReportAgent 抛异常通常因为: (1) session/agent_run 缺数据 — read_blackboard 看是否有 evidence; (2) ReportContextBuilder 拉表失败 — 看 traceback; (3) Pydantic 校验失败 — 检查 args 拼写.": "ReportAgent errors commonly arise from (1) missing session/agent_run data: inspect evidence with read_blackboard; (2) ReportContextBuilder database reads: inspect the traceback; (3) Pydantic validation: check argument names.",
    "report 已生成. 若 validation_status=failed (PoC 阶段常见, NotebookLM 引用难反查到 internal document_id 时 FaithfulnessChecker 会标 overconfident_language), 不阻塞 finalize. 可选: 看 validation_issues 决定是否补 query_rag 后再调一次 generate_report 看 issues 减少, 或直接 finalize.": "The report was generated. validation_status=failed does not block finalize (FaithfulnessChecker may flag overconfident_language when NotebookLM citations cannot be resolved to an internal document_id). Review validation_issues and optionally add query_rag evidence before generating another report, or proceed to finalize.",
    "拿到 evidence_ids, 建议立即 note_finding(text='...', evidence_ids=[...]) 把 '我看到了什么 / 这意味着什么 / 与哪个候选故障一致' 写下来 —— 它是后续 finalize/update_hypothesis 引用证据的可靠锚点. observed 数值细节之后可用 read_evidence(evidence_id) 精确找回, 不要凭记忆复述.": "After receiving evidence_ids, record observations, interpretation and relevant hypotheses with note_finding(text='...', evidence_ids=[...]). This anchors later finalize/update_hypothesis explanations. Retrieve exact observed values with read_evidence(evidence_id) rather than recalling them from memory.",
    "name 必须严格匹配上面 available_hypothesis_names 之一 (大小写敏感, 不能有前缀/后缀). 标准假设的命名规范: <component>_<fault_mode> / <condition> / <kinematic_state>. 如果你想调整的故障不在列表里, 改用 note_finding 记录而不是 update_hypothesis.": "name must exactly match an available_hypothesis_names entry (case-sensitive, without prefixes/suffixes). Naming patterns are <component>_<fault_mode> / <condition> / <kinematic_state>. Record unlisted fault interpretations with note_finding instead of update_hypothesis.",
    "session 的 hypothesis 表为空 — start_session_atomic 未正确初始化, 这是后端 bug, 请用 note_finding 记录推理然后跳过 update_hypothesis.": "The session hypothesis table is empty: start_session_atomic did not initialize it correctly. Record the interpretation with note_finding and skip update_hypothesis.",
}


def _compile(source: str):
    parts = []
    for literal, name, _, _ in Formatter().parse(source):
        parts.append(re.escape(literal))
        if name:
            parts.append(f"(?P<{name}>.*?)")
    return re.compile("".join(parts), re.DOTALL)


_RULES = [(_compile(source), target) for source, target in TEMPLATES]


def controller_text(text: str, language: str = "zh") -> str:
    if language != "en" or not isinstance(text, str):
        return text
    clean = text.strip()
    if clean in EXACT:
        return EXACT[clean]
    for pattern, target in _RULES:
        match = pattern.fullmatch(clean)
        if match:
            values = match.groupdict()
            if "details" in values:
                values["details"] = "; ".join(controller_text(p, language) for p in values["details"].split("; "))
            return target.format(**values)
    # Compound warnings are assembled from independently generated messages.
    progress = re.fullmatch(r"(.*?) 已用步数 (\d+)/(\d+)\.", clean, re.DOTALL)
    if progress:
        return controller_text(progress[1], language) + f" Steps used: {progress[2]}/{progress[3]}."
    if " | " in clean:
        return " | ".join(controller_text(part, language) for part in clean.split(" | "))
    if "; " in clean and clean.endswith("."):
        parts = clean[:-1].split("; ")
        translated = [controller_text(part, language) for part in parts]
        if translated != parts:
            return "; ".join(translated) + "."
    if clean.endswith(".") and clean[:-1] in EXACT:
        return EXACT[clean[:-1]] + "."
    return text


_TEXT = frozenset({"error", "hint", "note", "warning", "warnings", "followup_actions", "required_followups", "hallucination_details", "reason"})
_RAW = frozenset({"thought", "reasoning", "text", "answer_text", "answer_preview", "question", "content", "raw", "raw_text", "raw_llm_output", "action", "args", "citations", "rag_claims"})


def controller_payload(payload: Any, language: str = "zh") -> Any:
    """Localize known controller fields without altering source prose or numbers."""
    if language != "en":
        return payload

    def visit(value, translate=False):
        if isinstance(value, str):
            return controller_text(value, language) if translate else value
        if isinstance(value, list):
            return [visit(item, translate) for item in value]
        if isinstance(value, dict):
            return {key: item if key in _RAW else visit(item, key in _TEXT) for key, item in value.items()}
        return value

    return visit(payload)
