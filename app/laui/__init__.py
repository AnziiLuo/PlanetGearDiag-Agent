"""阶段 6 PR 6.6：``app/laui/``（吸收自 ``visualization/``）。

为什么合并到 ``app/laui/``
--------------------------
- ``visualization/`` 唯一外部生产入口是 ``LAUIStateBuilder``，仅被 ``app/api/routes_laui.py``
  调用 —— 它本质就是 *LAUI 路由的 read model builder*，与 routes 同生命周期；
- 当前还没有"通用可视化层"的需求（图谱由 skills + dsp/artifacts 生成 artifact，
  不在这里渲染），独立顶层目录 ``visualization/`` 名实不符；
- 与 v2 借鉴一致（实施方案 §1.1.5 / §7.1.2）：visualization → app/laui，让顶层
  目录数从 20 → 14，且 LAUI 相关文件聚拢在一起便于维护。

模块清单（保留原 8 个文件）
---------------------------
- ``laui_state_builder``       : 唯一外部生产入口，聚合 session 诊断状态
- ``hypothesis_board_renderer``: 把 hypothesis 压缩成假设表格行
- ``evidence_graph_renderer``  : 把 evidence/edges 压缩成图摘要
- ``tool_trace_renderer``      : 把 tool_call 压缩成轨迹列表
- ``plot_registry``            : artifact manifest 注册表（内部用）
- ``figure_selector``          : 选 figure 给报告 section
- ``report_figure_manifest``   : 报告图谱 manifest 构造
- ``signal_plot_manifest``     : 信号图谱 manifest 构造

向后兼容
--------
旧路径 ``from visualization.<module> import ...`` 通过 ``visualization/`` 下
的 re-export 保留 1 个 release。1-2 release 后删除整个 ``visualization/``
顶层目录。
"""
