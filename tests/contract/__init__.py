"""阶段 3 / 6 引入的"合约测试"目录。

定位
----
- ``unit/``：单文件函数行为；
- ``integration/``：跨 repository / agent / route 的端到端断言；
- ``e2e/``：模拟真实用户操作的全流程；
- ``contract/`` （本目录）：跨模块约束 / 静态结构性不变量。

合约测试的特点：不跑业务逻辑，只断言"代码本身是否满足某个契约"，例如：

- ``test_schema_alignment.py``       —— 跨 schema 字段对齐（阶段 3 PR 3.9）
- ``test_dual_source_removed.py``    —— grep-style 静态检查（阶段 3 PR 3.9）
- ``test_alembic_sync.py``           —— alembic head 与 ``db.models`` 同步（阶段 6 PR 6.3）

新增合约测试时优先放在这里，而不是 unit / integration。
"""
