"""回归测试: ``_tool_call_skill`` 在参数校验失败时返回 ``params_validation_failed``,
而不是因 ``ValidationRecord.passed`` 不存在崩成 ``tool_error``.

Bug 史: ``agents/agentic_controller.py`` 历史代码

    issues = [v.message for v in validations if not v.passed]

访问了 ``ValidationRecord`` 不存在的 ``.passed`` 字段 (该 schema 只有 ``.status``,
取值 ``"pass"`` / ``"warn"``), 抛 ``AttributeError: 'ValidationRecord' object has no
attribute 'passed'``, 被 ``_dispatch`` 外层 (agentic_controller.py:430-432) 包成
``{"status": "tool_error", ...}``, 掩盖了本应返回给 LLM 的 ``params_validation_failed``
自纠正信息.

本测试直接调用**真正的** ``_tool_call_skill`` (用 ``object.__new__`` 跳过重型 ``__init__``,
只注入该分支触碰到的依赖), 强制 ``build_parameter_plan`` 返回
``validation_passed=False`` + 含 ``status="warn"`` 的 ``ValidationRecord``,
断言返回 ``params_validation_failed`` 且不抛 ``AttributeError``.

注意 (见 envelope_spectrum错误分析与修复方案.md 的"勘误"):
**不要**把"无前序 band evidence"当作必然失败条件 —— 那条路径产出的是合法 default band +
``requires_human_confirmation`` (medium issue), ``validation_passed`` 仍为 True.
要构造真正的 ``validation_passed=False``, 用 high-severity 条件 (这里用越界
``high_hz >= Nyquist``).
"""
from __future__ import annotations

import agents._blackboard_summary as bb_mod
import agents.agentic_controller as ac_mod
import db.repositories.session_repository as sess_mod
from agents.agentic_controller import AgenticController
from schemas.analysis_schema import SignalSelection
from schemas.parameter_schema import ParameterPlan, ValidationRecord


# ---------------------------------------------------------------------------
# Fakes — 只覆盖 _tool_call_skill 在失败分支 (return 于 agentic_controller.py:796) 前
# 触碰到的协作者, 不实例化重型 __init__ (LLM provider / RAGFactory / 全套 repo).
# ---------------------------------------------------------------------------


class _FakeSession:
    signal_ids = ["SIG1"]


class _FakeSessionRepo:
    def __init__(self, _db):  # 调用形态: SessionRepository(self.db)
        pass

    def get(self, _session_id):
        return _FakeSession()


class _FakeRefRepo:
    """envelope_spectrum 在 _SKILLS_BENEFITING_FROM_REFERENCE 集;
    get_by_session 返回非 None 以跳过 best-effort 理论参照构建."""

    def __init__(self, _db):
        pass

    def get_by_session(self, _session_id):
        return object()


class _FakeBlackboard:
    usable_segment_ids = ["SEG1"]


class _FakeBlackboardRepo:
    def get(self, _session_id):
        return _FakeBlackboard()


class _FakeHypothesisRepo:
    def list_by_session(self, _session_id):
        return []


class _FakePlanRepo:
    def create(self, plan):
        return plan


class _FakeValidationRepo:
    def __init__(self):
        self.saved = None

    def create_many(self, items):
        self.saved = list(items)
        return self.saved


def _forced_plan_and_validations():
    """模拟 ParameterAgent 在 high-severity (越界 band) 下的输出形态.

    与 agents/parameter_agent.py:178-199 的产出结构对齐: 总有一条 status="pass" 记录,
    high issue 存在时追加一条 status="warn" 记录 (message 是拼接串)."""
    issue_text = "band.high_hz: Band high_hz must be below Nyquist frequency."
    plan = ParameterPlan(
        parameter_plan_id="PP_test",
        agent_run_id="AR_test",
        step_index=3,
        skill_name="envelope_spectrum",
        signal_selection=SignalSelection(signal_id="SIG1"),
        parameters={"low_hz": 100.0, "high_hz": 99999.0},
        validation_passed=False,  # 仅 high-severity 会打成 False
        validation_issues=[issue_text],
    )
    validations = [
        ValidationRecord(
            validation_record_id="",
            agent_run_id="AR_test",
            step_index=3,
            rule_name="diagnostic_question_present",
            status="pass",
            message="diagnostic_question is attached to tool parameters",
        ),
        ValidationRecord(
            validation_record_id="",
            agent_run_id="AR_test",
            step_index=3,
            rule_name="parameter_issues",
            status="warn",
            message=issue_text,
        ),
    ]
    return plan, validations


class _FakeParameterAgent:
    def build_parameter_plan(self, **_kwargs):
        return _forced_plan_and_validations()


def _make_controller(monkeypatch) -> AgenticController:
    # SessionRepository 在 _tool_call_skill 内部 import, patch 其源模块属性即可在调用时命中.
    monkeypatch.setattr(sess_mod, "SessionRepository", _FakeSessionRepo)
    # TheoreticalReferenceRepository 在 agentic_controller 模块级 import.
    monkeypatch.setattr(ac_mod, "TheoreticalReferenceRepository", _FakeRefRepo)
    # build_compact_blackboard_summary 在函数内 import; 失败分支不依赖其内容, 置空即可.
    monkeypatch.setattr(bb_mod, "build_compact_blackboard_summary", lambda **_k: {})

    ctrl = object.__new__(AgenticController)  # 跳过重型 __init__
    ctrl.db = object()
    ctrl.session_id = "DS_test"
    ctrl.agent_run_id = "AR_test"
    ctrl.parameter_agent = _FakeParameterAgent()
    ctrl.blackboard_repo = _FakeBlackboardRepo()
    ctrl.hypothesis_repo = _FakeHypothesisRepo()
    ctrl.evidence_repo = object()  # 只透传给 (已 patch 的) summary
    ctrl.signal_repo = object()  # 作为 build_parameter_plan 实参求值, 必须存在
    ctrl.plan_repo = _FakePlanRepo()
    ctrl.validation_repo = _FakeValidationRepo()
    return ctrl


def test_params_validation_failed_not_tool_error(monkeypatch):
    """validation_passed=False + 含非 pass 的 ValidationRecord ->
    返回 params_validation_failed, 绝不因 .passed 崩成 tool_error."""
    ctrl = _make_controller(monkeypatch)

    result = ctrl._tool_call_skill(
        {
            "name": "envelope_spectrum",
            "diagnostic_question": "check sun fault periodic impulses",
            "params": {},
        },
        step_index=3,
    )

    # 回归核心: 不是 tool_error (旧代码会因 ValidationRecord.passed AttributeError 走到这).
    assert result["status"] == "params_validation_failed", result
    assert result["skill"] == "envelope_spectrum"

    # high-severity issue 必须出现在 issues 里 (来自 plan.validation_issues).
    assert any("high_hz" in s for s in result["issues"]), result["issues"]

    # status="pass" 记录的 message 不应混入 issues (按 status 过滤的正确性).
    assert all(
        "diagnostic_question is attached" not in s for s in result["issues"]
    ), result["issues"]

    # params_preview / parameter_plan_id 字段完整.
    assert result["params_preview"]["high_hz"] == 99999.0
    assert result["parameter_plan_id"] == "PP_test"


def test_validation_records_have_no_passed_attribute():
    """钉死契约: ValidationRecord 只有 status, 没有 passed —— 防止有人再写 v.passed."""
    rec = ValidationRecord(
        validation_record_id="VR1",
        agent_run_id="AR_test",
        step_index=0,
        rule_name="r",
        status="warn",
        message="m",
    )
    assert not hasattr(rec, "passed")
    assert rec.status == "warn"
