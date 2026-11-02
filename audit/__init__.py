"""阶段 6 PR 6.4：``audit/`` 顶层模块（改名自 ``governance/``）。

为什么改名
----------
- ``governance/`` 在规划里本来是 *Layer 9 治理与评测层*：安全规则 / PII 过滤 /
  风险分级 / 人工审批 / 审计 / 合规报告。但实际只剩 ``audit_logger.py`` 一个
  32 行的 DB 写入薄封装（``risk_classifier.py`` 89 行已在阶段 2 删除）；
- ``governance模块分析与修改.md`` §6 一句话总结：governance/ 的 *职能并非缺失*，
  而是被沉到了下游业务模块（report/recommendation_guard / report/confidence_language_guard /
  report/report_validator / human_review/approval_gate）。剩下的"audit_logger 薄封装"
  没必要顶着 governance 这种宏大命名 —— 改名为 ``audit/`` 名实相符；
- 这是阶段 6 PR 6.4 的内容，配合 v3 主张"删 > 修 > 合并 > 新增"。

向后兼容
--------
旧路径 ``from governance.audit_logger import AuditLogger`` 通过
``governance/__init__.py`` 与 ``governance/audit_logger.py`` 的 re-export
保留 1 个 release，给 routes / agents / docs 留迁移期。1-2 个 release 后删除
``governance/`` 整个目录。
"""

from audit.audit_logger import AuditLogger

__all__ = ["AuditLogger"]
