"""SQLAlchemy 引擎 + Session 工厂 + 依赖注入。

阶段 1 的关键点
----------------
* SQLite 默认即可跑通全部测试，``check_same_thread=False`` 是为了让 FastAPI 的
  线程池可以共享 engine（仅 SQLite 需要这个 flag，其他后端忽略）；
* ``Base = declarative_base()`` 是阶段 1 的 ORM 基类，``db/models.py`` 的所有表都
  继承它；新增表后必须 ``import db.models`` 才会注册到 ``Base.metadata``；
* ``get_db`` 是 FastAPI 依赖注入入口；测试中通常不直接调用，而是通过
  ``tests/conftest.py`` 的 ``db_session`` fixture 拿独立 session。
"""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from core.config import get_settings

settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, future=True, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖注入用：每次请求拿一个 Session，请求结束自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
