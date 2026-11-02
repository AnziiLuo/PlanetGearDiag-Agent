"""Local alembic migration directory (NOT a Python package).

阶段 6 PR 6.3：本目录是 alembic 的 ``script_location``（迁移脚本目录），
不是 Python 包。但因目录名同名，会让 ``import alembic`` 优先命中这里而不是
``site-packages`` 中已安装的 alembic 工具包，导致 ``from alembic import command``
失败（``alembic模块分析与修改.md`` §6 P0 接通方案需要 ``alembic.command``）。

解决方法：本 ``__init__.py`` 显式 re-export 安装版 alembic 的所有公开符号，
让"本地 alembic/"与"已安装 alembic/"在调用方看起来一致。具体做法：

1. 用 ``importlib.util.find_spec`` 在 *site-packages 而非本目录* 中找 alembic；
2. 加载并把它的 ``__dict__`` 合并到本模块；
3. 这样 ``from alembic import command`` 就能拿到真正的 ``alembic.command``。
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys


def _norm_dir(path: str) -> str:
    """规范化目录路径用于比较：吸收正反斜杠、大小写、相对路径差异。

    Windows 上 sys.path 里项目根常是正斜杠 (E:/proj)，而本模块 __file__ 是反斜杠
    (E:\\proj\\alembic\\__init__.py)，原先的 ``here.startswith(path)`` 会失配，
    导致本地 alembic 目录没被排除 → ``find_spec`` 找回自身 → 无限递归 RecursionError。
    """
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _load_installed_alembic() -> None:
    """从 site-packages 加载真实的 alembic，把符号 merge 到本模块。"""
    # 当前模块的 __file__ 在本目录；找 sys.path 上 *排除本目录与项目根* 的 alembic
    here = sys.modules[__name__].__file__
    if here is None:
        return
    local_pkg_dir = _norm_dir(os.path.dirname(here))                 # .../alembic
    project_root = _norm_dir(os.path.dirname(os.path.dirname(here)))  # 项目根
    candidates: list[str] = []
    for path in sys.path:
        if not path:
            continue
        # 跳过本目录与项目根目录（规范化后比较，避免找回到自己）
        normed = _norm_dir(path)
        if normed == local_pkg_dir or normed == project_root:
            continue
        candidates.append(path)
    spec = importlib.machinery.PathFinder.find_spec("alembic", path=candidates)
    if spec is None or spec.loader is None:
        return
    module = importlib.util.module_from_spec(spec)
    # 临时把 sys.modules 指向新加载的，避免子模块 import 时回到本目录
    sys.modules[__name__] = module
    try:
        spec.loader.exec_module(module)
    finally:
        # 把符号 merge 回本模块以便后续查询，但保留 sys.modules 指向已安装版
        # （让 from alembic import command 等都看到 site-packages 版本）
        pass


_load_installed_alembic()
