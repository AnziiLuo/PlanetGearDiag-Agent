"""阶段 5 PR 5.3：跨模块公共 helper。

立场
----
这里集中放被 ``app/api/routes_*`` 与 ``evaluation/runners/*`` 共用的"业务装配
脚手架"。设计的核心目的是：

1. **打破 `evaluation → app.api` 反向依赖**：``evaluation/runners`` 之前直接
   ``from app.api.routes_sessions import start_session``，是阶段 8 拍脑袋的快捷
   方案，违反 v3 主张的"app.api 是最外层、不被业务包反向调用"分层。本目录把
   "启动一个 DiagnosticSession 所需的 4 步副作用"抽出来，让 routes_sessions
   与 evaluation runners 两条入口都从这里调用。

2. **集中事务装配 / 失败回滚**：``routes_sessions.start_session`` 现状是 4 步
   连续 commit，前一步失败后续不执行；但前一步已经写库的状态会留在数据库
   里。现在 helper 一处统一做 best-effort 清理，让任何一步失败都尽量回到"未
   开始"状态，避免半初始化的 session（``app模块分析与修改.md`` §5.4 D2 详述）。

3. **不引入 service 层**：v3 主张 routes 单跳调 repository / agent，不抽
   ``app/services/``。helper 不是 service —— 它只是把"路由内部多步逻辑"抽出来
   给"非路由调用方"复用，函数签名与 routes 内联实现一一对应，没有面向
   接口的抽象。

不做的事
--------
- ❌ 不做异步事务（阶段 9 之后再考虑 task queue）
- ❌ 不重写 repository 让它们停止 ``self.db.commit()``（涉及 40+ repo 的大改）
- ❌ 不抽更多业务逻辑到 helper —— 只放有真实复用方的内容
"""
