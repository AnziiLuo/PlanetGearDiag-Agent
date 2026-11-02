"""PoC controller 的原生 tool-use schema 单一来源 (llm_provider修改方案 第 3 步)。

立场:
- 这里是**唯一**的工具清单定义处; ``AgenticController._dispatch`` 与本清单的
  一致性由 tests/unit/test_controller_tool_schemas.py 固化 (I2/E8 同型防漂移);
- schema 是 Anthropic tool 形状 ({name, description, input_schema});
- 语义细节 (先决条件/闸门/时机) 仍以 SYSTEM_PROMPT 文档为准, description 只写
  一句话 —— 长文档进 system prompt 才能吃缓存, 塞进 tools 会重复计费;
- 号池实测: 自定义工具名可用, tool_choice 字段默认不发 (provider 决定)。
"""
from __future__ import annotations

from typing import Any


def _obj(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required or []}


def _s(desc: str = "") -> dict[str, str]:
    return {"type": "string", "description": desc} if desc else {"type": "string"}


CONTROLLER_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_skills",
        "description": "列出全部诊断 skill 的 action card (名称/描述/意图/前提)。",
        "input_schema": _obj({}),
    },
    {
        "name": "read_blackboard",
        "description": "读 session 黑板: 信号/资产/理论参照/假设榜/evidence 摘要/已执行 skill。",
        "input_schema": _obj({}),
    },
    {
        "name": "call_skill",
        "description": "调用一个诊断 skill; 参数由 ParameterAgent 自动装填, params 仅传显式覆盖。",
        "input_schema": _obj(
            {
                "name": _s("skill 名, 须在 list_skills 清单内"),
                "diagnostic_question": _s("本次调用要回答的诊断问题"),
                "params": {"type": "object", "description": "可选参数覆盖 (低/高频带、nperseg 等)"},
            },
            ["name"],
        ),
    },
    {
        "name": "inspect_spectrum",
        "description": "在历史 tool_call 的 offload 谱数组上确定性重提峰, 可对照 ref_grid 频率网格; 构件特征频率(如 planet_local 14.3Hz 族)的显式核查优先用它。",
        "input_schema": _obj(
            {
                "tool_call_id": _s("历史 call_skill 返回的 TC_ id (与 skill_name 二选一)"),
                "skill_name": _s("skill 名, 自动解析该 skill 最近一次有 offload 的成功调用"),
                "x_min_hz": {"type": "number"},
                "x_max_hz": {"type": "number"},
                "top_n": {"type": "integer", "description": "≤25"},
                "ref_grid": {"type": "array", "items": {"type": "number"}},
            },
        ),
    },
    {
        "name": "read_evidence",
        "description": "按 evidence_id 精确回读历史 evidence 的完整 observed 数值 (字段感知压缩); 复核早期证据细节用它, 不要凭记忆复述数字。",
        "input_schema": _obj({"evidence_id": _s("EV_ 开头的 evidence id")}, ["evidence_id"]),
    },
    {
        "name": "query_rag",
        "description": "NotebookLM/本地文献检索; purpose 影响 claim 分类; 避免'已确定 X'式确认提问。",
        "input_schema": _obj(
            {
                "question": _s("检索问题"),
                "purpose": _s("method_applicability/failure_feature/case_similarity/alternative_explanation/critic_support 等"),
                "related_evidence_ids": {"type": "array", "items": {"type": "string"}},
                "related_hypothesis_ids": {"type": "array", "items": {"type": "string"}},
            },
            ["question"],
        ),
    },
    {
        "name": "note_finding",
        "description": "记录关键发现 (滚动窗外仍可引用的锚点); 建议附 evidence_ids。",
        "input_schema": _obj(
            {
                "text": _s("发现内容"),
                "evidence_ids": {"type": "array", "items": {"type": "string"}},
                "source_chunk_ids": {"type": "array", "items": {"type": "string"}},
            },
            ["text"],
        ),
    },
    {
        "name": "update_hypothesis",
        "description": "对某假设做限幅 LLM 调分; 必须挂 anchor (EV_/TC_/RAG_CLAIM:: 之一)。",
        "input_schema": _obj(
            {
                "name": _s("假设名"),
                "delta": {"type": "number", "description": "[-0.15, 0.15]"},
                "reason": _s("调分理由"),
                "evidence_ids": {"type": "array", "items": {"type": "string"}},
                "source_chunk_ids": {"type": "array", "items": {"type": "string"}},
            },
            ["name", "delta", "reason"],
        ),
    },
    {
        "name": "run_critic",
        "description": "跑 deterministic critic: 反证/替代解释/过度声明/缺失上下文。",
        "input_schema": _obj({}),
    },
    {
        "name": "assess_confidence",
        "description": "对指定假设跑规则置信度校准。",
        "input_schema": _obj({"hypothesis_name": _s("假设名")}, ["hypothesis_name"]),
    },
    {
        "name": "generate_report",
        "description": "生成结构化诊断报告 (finalize 的硬前提); 返回 validation issues 供反推补证。",
        "input_schema": _obj(
            {
                "report_type": _s(),
                "language": _s("zh/en"),
                "include_appendix": {"type": "boolean"},
                "user_instructions": _s(),
            }
        ),
    },
    {
        "name": "finalize",
        "description": "收尾定论; 受判别闸 (top-2 分差<0.15 须判别证据) 与 E5 漏报升级闸约束。",
        "input_schema": _obj(
            {
                "top_hypothesis": _s("首要假设名"),
                "severity": _s("early/moderate/severe/unknown"),
                "confidence": _s("very_low/low/medium/high"),
                "reasoning": _s("≥50 字总结"),
                "discriminating_evidence_ids": {"type": "array", "items": {"type": "string"}},
            },
            ["top_hypothesis", "confidence", "reasoning"],
        ),
    },
    # ---- 受控只读自救工具 (替代 CLI 白送的 Read/Grep/Glob; 项目根白名单 + 截断) ----
    {
        "name": "Read",
        "description": "读项目内文件 (只读, 截断); 用于 skill 报错时查 precondition 源码。",
        "input_schema": _obj(
            {
                "file_path": _s("项目内相对/绝对路径"),
                "offset": {"type": "integer", "description": "起始行 (1-based)"},
                "limit": {"type": "integer", "description": "行数, 默认 120"},
            },
            ["file_path"],
        ),
    },
    {
        "name": "Grep",
        "description": "在项目源码中正则检索 (只读, 最多 50 条命中)。",
        "input_schema": _obj(
            {
                "pattern": _s("正则"),
                "path": _s("限定目录, 默认项目根"),
                "glob": _s("文件名过滤, 如 *.py"),
            },
            ["pattern"],
        ),
    },
    {
        "name": "Glob",
        "description": "按 glob 模式列项目文件 (只读, 最多 100 条)。",
        "input_schema": _obj({"pattern": _s("如 skills/**/*.py")}, ["pattern"]),
    },
]

CONTROLLER_TOOL_NAMES: frozenset[str] = frozenset(t["name"] for t in CONTROLLER_TOOLS)


def build_controller_tools() -> list[dict[str, Any]]:
    """返回 controller 的 Anthropic tools 定义 (深拷贝防调用方污染)。"""
    import copy

    return copy.deepcopy(CONTROLLER_TOOLS)
