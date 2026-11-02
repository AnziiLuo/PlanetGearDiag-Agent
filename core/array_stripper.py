"""P0 修复: 把 ``SkillResult.output`` 里的大数组剥离到对象存储, DB 只存 URI 摘要.

背景:
- ``tool_calls.output`` 列是 JSON, 任何 skill 把整段 envelope_signal / spectrum
  y_values 塞进 ``SkillResult.output`` 时, ToolCallRepository 会把它原样写进
  SQLite TEXT. 56 行 evidence + 64 行 tool_call 实测能把 stage1.db 撑到 651 MB,
  其中 322 MB 是 freelist (从未 VACUUM), 真实数据也是几百 MB —— 因为 envelope_signal
  120 万点数组单行就 45 MB.
- 没有任何下游代码 (ReportContextBuilder / AgenticController / hypothesis_agent)
  实际读取 ``tool_call.output`` 的内容字段, 都是 dump 元数据 (skill_name / status).
  所以剥离是无侵入修复.

策略:
- ``strip_large_arrays(payload, tool_call_id, object_store, threshold=50)``
- 递归扫描 payload, 找出所有 ``list[number]`` 且 ``len > threshold`` 的字段;
- 写到 ``{object_store.root}/_tool_outputs/{tool_call_id}.npz`` (单文件多 key);
- 原字段替换为 placeholder ``{"_array_uri": ..., "_array_key": ..., "_shape": [n],
  "_dtype": ..., "_len": n, "_preview_head": [...], "_preview_tail": [...]}``;
- 报告 / 反查时可用 ``hydrate_array(placeholder, object_store)`` 拿回 numpy array.

注意:
- 不动 ``EvidenceObject.observed`` (DB 实测 <8 KB / 行, 没必要);
- ``threshold=50`` 让 top_peaks[:10] / mesh_frequency.harmonics_hz[:5] 这类
  必须保留可读性的小列表原样进 DB; 真正占体量的都 > 1000.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np

from data.storage.local_store import LocalObjectStore

# 数组长度阈值: 超过此长度的 list[number] 才剥离. top_peaks/harmonics 都 < 50.
DEFAULT_THRESHOLD = 50
# 预览样本数 (头/尾各 N), 写进 DB 占位符方便人肉肉眼检查
PREVIEW_N = 5

ARRAY_MARKER = "_array_uri"


def is_numeric_array(value: Any, threshold: int) -> bool:
    """True iff ``value`` is a list of >threshold numeric scalars."""
    if not isinstance(value, list) or len(value) <= threshold:
        return False
    # 抽样前 8 个元素判断是否纯数值, 避免遍历整段
    for item in value[: min(8, len(value))]:
        if not isinstance(item, (int, float)) or isinstance(item, bool):
            return False
    return True


def _collect(node: Any, path: tuple[Any, ...], out: list[tuple[tuple[Any, ...], list]], threshold: int) -> None:
    """递归收集 (path, list) 对. path 是 dict key / list index 的混合 tuple."""
    if isinstance(node, dict):
        for k, v in node.items():
            if is_numeric_array(v, threshold):
                out.append((path + (k,), v))
            else:
                _collect(v, path + (k,), out, threshold)
    elif isinstance(node, list):
        # 对 list 内嵌 dict 的情况 (e.g. top_peaks: [{x_value, amplitude}, ...]) 继续递归
        for i, item in enumerate(node):
            _collect(item, path + (i,), out, threshold)


def _set_at(payload: Any, path: tuple[Any, ...], value: Any) -> None:
    """按 path tuple 在 dict/list 树里赋值."""
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value


def _path_to_npz_key(path: tuple[Any, ...]) -> str:
    """tuple(('envelope_analysis', 'envelope_signal')) -> 'envelope_analysis.envelope_signal'."""
    return ".".join(str(p) for p in path)


def strip_large_arrays(
    payload: dict[str, Any],
    *,
    tool_call_id: str,
    object_store: LocalObjectStore | None,
    threshold: int = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    """剥离 payload 里 >threshold 的 numeric list 到 .npz, 返回新 payload.

    若 ``object_store`` 为 None (单元测试 / mocked SignalAgent), 直接返回原 payload
    不做剥离, 让上游决策 (跑测试时不写文件).
    """
    if not isinstance(payload, dict) or object_store is None:
        return payload

    collected: list[tuple[tuple[Any, ...], list]] = []
    _collect(payload, (), collected, threshold)
    if not collected:
        return payload  # 没有大数组, 直接返回

    # 写 npz: 一个 tool_call 一个文件, 多 key
    arrays: dict[str, np.ndarray] = {}
    for path, value in collected:
        key = _path_to_npz_key(path)
        try:
            arrays[key] = np.asarray(value)
        except Exception:  # noqa: BLE001
            # 若转 ndarray 失败 (混合类型 / NaN issue) 就跳过这一条, 保留原 list
            continue

    if not arrays:
        return payload

    rel_path = f"_tool_outputs/{tool_call_id}.npz"
    abs_path = object_store.root / rel_path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(abs_path, **arrays)
    uri = f"local://{rel_path}"

    # 浅拷贝顶层 + 原地改 (避免污染调用方传入的 dict): SkillResult.output 是 pydantic
    # 已转 dict, 浅拷贝 + 嵌套树共享 ref 是安全的因为我们立刻覆盖目标 leaf.
    out: dict[str, Any] = {**payload}
    for path, value in collected:
        key = _path_to_npz_key(path)
        if key not in arrays:
            continue  # 转 ndarray 失败的那条
        arr = arrays[key]
        placeholder = {
            ARRAY_MARKER: uri,
            "_array_key": key,
            "_shape": list(arr.shape),
            "_dtype": str(arr.dtype),
            "_len": int(arr.shape[0]) if arr.ndim else 0,
            "_preview_head": [float(x) for x in arr.flat[:PREVIEW_N]],
            "_preview_tail": [float(x) for x in arr.flat[-PREVIEW_N:]] if arr.size > PREVIEW_N else [],
        }
        _set_at(out, path, placeholder)
    return out


def is_stripped_placeholder(value: Any) -> bool:
    """判断 dict 是否是剥离后的占位 (报告 / 反查时用)."""
    return isinstance(value, dict) and ARRAY_MARKER in value and "_array_key" in value


def hydrate_array(placeholder: dict[str, Any], object_store: LocalObjectStore) -> np.ndarray:
    """从 placeholder 拿回原 numpy array. 报告/可视化反查时用."""
    if not is_stripped_placeholder(placeholder):
        raise ValueError("not a stripped array placeholder")
    uri = placeholder[ARRAY_MARKER]
    key = placeholder["_array_key"]
    npz_path = object_store.resolve_uri(uri)
    with np.load(npz_path) as data:
        return np.asarray(data[key])
