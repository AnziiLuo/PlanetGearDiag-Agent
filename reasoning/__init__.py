"""阶段 6 PR 6.5：``reasoning/`` 顶层模块（改名自 ``hypothesis_validation/``）。

为什么改名
----------
``hypothesis_validation/`` 原名只描述"验证假设"这一动作，但模块内 14 个文件
覆盖：候选假设定义 / 评分 / 证据图 / 一致性 / 反证 / 替代解释 / 置信校准 /
下一步问题 / 行动推荐 —— 这是一整套 *证据驱动推理*，不只是"验证"。

阶段 6 PR 6.5 改名为 ``reasoning/``：
- 名实相符：reasoning 涵盖 hypothesis、evidence、contradiction、next-question
  四类对象的端到端推理，不仅仅是 hypothesis 的一个子动作；
- 与规划 §11 一致："reasoning 是项目的诊断推理引擎"；
- 阶段 4 落地时本来就准备改名（``hypothesis_validation模块分析与修改.md`` §3.1
  指出 *规划本意是 skills/hypothesis_validation/ 但实际放在顶层*，这次改名
  顺便修复职责定位）。

子模块说明（保留原列表）
------------------------
- ``hypothesis_catalog``                 : 14 个候选故障假设定义
- ``hypothesis_initializer``             : 为某 session 初始化 HypothesisState 列表
- ``hypothesis_score_calculator``        : SUPPORT_MAP + score 计算
- ``evidence_graph_update``              : 把 evidence 写成图边
- ``evidence_to_hypothesis_mapper``      : 阶段 4 引入的语义映射器（支持上下文折扣）
- ``evidence_consistency_checker``       : 多方法一致性奖励
- ``contradiction_detector``             : 反证规则
- ``alternative_cause_generator``        : 替代解释生成
- ``confidence_calibrator``              : 置信度校准
- ``recommendation_builder``             : 旧版下一步问题生成器（简单版）
- ``next_question_generator``            : 阶段 4 引入的 YAML 驱动问题生成器
- ``next_best_action_recommender``       : 把问题包成可执行动作
- ``evidence_gap_analyzer``              : 缺失证据 → 推荐 skill 列表

向后兼容
--------
旧路径 ``from hypothesis_validation.xxx import ...`` 通过
``hypothesis_validation/__init__.py`` 与 ``hypothesis_validation/<module>.py``
的 re-export 保留 1 个 release 兼容期，给 agents / routes / tests 留迁移时间。
1-2 release 后删除 ``hypothesis_validation/`` 整个目录。
"""
from __future__ import annotations
