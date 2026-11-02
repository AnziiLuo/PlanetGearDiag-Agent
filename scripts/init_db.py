"""阶段 6 PR 6.3：``init_db`` 双轨建表 —— alembic（生产）/ create_all（dev）。

调用方式
--------
- ``python scripts/init_db.py``                 → ``Base.metadata.create_all``（dev / CI）
- ``python scripts/init_db.py --use-alembic``    → ``alembic upgrade head``（生产 / Postgres 部署）
- ``USE_ALEMBIC=true python scripts/init_db.py`` → 同上（与 ``app/main.py`` 一致约定）

设计原因（``alembic模块分析与修改.md`` §6 P0 + 阶段 6 PR 6.3）：
- 生产切 Postgres 必须用 alembic，``create_all`` 没法做列变更 / 索引重建 /
  数据迁移；
- 开发期 SQLite + create_all 已能满足 dev/CI 需求，强制切到 alembic 会让
  本地环境每次都跑 8 份迁移，体验差。
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from db.database import Base, engine
import db.models  # noqa: F401

_logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize database schema.")
    parser.add_argument(
        "--use-alembic",
        action="store_true",
        default=os.environ.get("USE_ALEMBIC", "").lower() in ("1", "true", "yes"),
        help="Run 'alembic upgrade head' instead of Base.metadata.create_all "
        "(use this for production / Postgres deployments).",
    )
    args = parser.parse_args()

    if args.use_alembic:
        try:
            from alembic import command
            from alembic.config import Config as AlembicConfig

            from core.config import get_settings

            ini_path = Path(__file__).resolve().parents[1] / "alembic.ini"
            cfg = AlembicConfig(str(ini_path))
            cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
            command.upgrade(cfg, "head")
            print("database upgraded to head via alembic")
        except Exception as exc:  # noqa: BLE001
            print(f"alembic upgrade head failed: {exc}", file=sys.stderr)
            sys.exit(1)
    else:
        Base.metadata.create_all(bind=engine)
        from db.schema_compat import ensure_report_language_column

        ensure_report_language_column(engine)
        print("database initialized via create_all")


if __name__ == "__main__":
    main()
