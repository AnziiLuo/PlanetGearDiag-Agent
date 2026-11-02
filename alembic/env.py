"""阶段 6 PR 6.3：从 ``core.config.Settings.database_url`` 读取 URL。

之前
----
``alembic.ini`` 硬编码 ``sqlalchemy.url = sqlite:///./stage1.db``，与
``.env`` / ``Settings`` 的 ``DATABASE_URL`` 不同步。切到 Postgres 时这条 url
必须手改或被覆盖（``alembic模块分析与修改.md`` §5.3）。

现在
----
本 ``env.py`` 在 alembic 启动时调 ``get_settings().database_url`` 把当前的
URL 写回 alembic 配置。这样：

- 开发/CI：仍用默认 SQLite；
- 生产：``DATABASE_URL=postgresql+psycopg://...`` 通过 ``.env`` 注入即可被
  alembic 命令（``alembic upgrade head``、CI 检查、本地手动）一并读到，无需
  另外维护 ``alembic.ini``。

同时新增 ``compare_type=True`` / ``compare_server_default=True`` 让
``alembic check`` 能感知列类型与默认值变化，给阶段 6 PR 6.3 的
``test_models_match_alembic`` 提供更精细的检测。
"""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from core.config import get_settings
from db.database import Base
import db.models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# 阶段 6 PR 6.3：把 DATABASE_URL（``.env`` / 默认值）写回 alembic 配置。
# 这样 ``alembic upgrade head`` 与运行时 ``app/main.py`` 共用同一个 URL，
# 不再需要在 ``alembic.ini`` 维护重复字段。**仅在调用方未显式提供 URL 时回填**，
# 让测试 / 一次性脚本能通过 ``cfg.set_main_option("sqlalchemy.url", ...)``
# 覆盖目标 DB（参见 ``tests/contract/test_alembic_sync.py``）。
if not config.get_main_option("sqlalchemy.url"):
    config.set_main_option("sqlalchemy.url", get_settings().database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
