"""统一 skill CLI: 直接模式下方便手工或 Claude Code 调任意 skill.

用法::

    .venv/bin/python -m scripts.skill_cli <skill_name> --session-id <DS_xxx> \\
        [--params '{"low_hz": 500, "high_hz": 1000}'] \\
        [--question "find planet_pass"]

输出: SkillRunResponse 的 JSON (含 tool_call_id / status / evidence_ids).

辅助命令::

    --list                    列出所有已注册 skill 的 name + description
    --session-info DS_xxx     显示该 session 的 asset/signal/reference 摘要
    --build-context DS_xxx    手工跑 ContextAgent.build_context_reference (步骤 1)

设计意图: 替代 inline `python -c "..."` 调 SignalAgent.run_skill, 让 CLAUDE.md
里的范例命令更简洁. 不引入新的业务逻辑, 只是 thin wrapper.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.context_agent import ContextAgent
from agents.signal_agent import SignalAgent
from app.dependencies import get_object_store, get_skill_registry
from db.database import SessionLocal
from db.repositories.session_repository import SessionRepository
from db.repositories.theoretical_reference_repository import TheoreticalReferenceRepository


def _cmd_list_skills() -> int:
    registry = get_skill_registry()
    cards = registry.list_action_cards()
    rows = sorted((c.get("name", "?"), (c.get("description") or "")[:90]) for c in cards)
    width = max(len(n) for n, _ in rows) + 2
    print(f"# {len(rows)} skills available")
    for n, d in rows:
        print(f"  {n:<{width}} {d}")
    return 0


def _cmd_session_info(session_id: str) -> int:
    db = SessionLocal()
    try:
        session = SessionRepository(db).get(session_id)
        if session is None:
            print(f"session not found: {session_id}", file=sys.stderr)
            return 2
        ref = TheoreticalReferenceRepository(db).get_by_session(session_id)
        info = {
            "session_id": session.session_id,
            "asset_id": session.asset_id,
            "signal_ids": list(session.signal_ids or []),
            "user_goal": session.user_goal,
            "theoretical_reference": (
                {
                    "reference_id": ref.reference_id,
                    "reliability": ref.reliability,
                    "mesh_frequency_hz": ref.mesh_frequency.value_hz,
                    "sideband_count": len(ref.sideband_candidates),
                    "warnings": ref.warnings,
                }
                if ref is not None
                else None
            ),
        }
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    finally:
        db.close()


def _cmd_build_context(session_id: str, signal_id: str | None) -> int:
    db = SessionLocal()
    try:
        out = ContextAgent(
            db=db, registry=get_skill_registry(), object_store=get_object_store()
        ).build_context_reference(session_id=session_id, signal_id=signal_id)
        print(json.dumps(
            {
                "reference_id": out.get("reference_id"),
                "reliability": out.get("reliability"),
                "mesh_frequency": out.get("mesh_frequency"),
                "sideband_count": len(out.get("sideband_candidates") or []),
                "warnings": out.get("warnings"),
            },
            ensure_ascii=False,
            indent=2,
        ))
        return 0
    finally:
        db.close()


def _print_offloaded_peaks(response_dict: dict, top_n: int = 15) -> None:
    """I4 (PoC改进建议): 大数组 offload 到 npz 后 CLI 只有指针 —— 就地加载并打印峰表摘要。"""
    import numpy as np
    from scipy.signal import find_peaks

    def _walk(node, found):
        if isinstance(node, dict):
            xs = node.get("x_values")
            ys = node.get("y_values")
            if (
                isinstance(xs, dict) and isinstance(ys, dict)
                and xs.get("_array_uri") and ys.get("_array_uri")
            ):
                found.append((xs, ys))
            for v in node.values():
                _walk(v, found)
        elif isinstance(node, list):
            for v in node:
                _walk(v, found)

    pairs: list = []
    _walk(response_dict, pairs)
    for xs, ys in pairs:
        try:
            uri = str(xs["_array_uri"]).replace("local://", "object_store/")
            z = np.load(uri)
            x = z[xs["_array_key"]]
            y = z[ys["_array_key"]]
            idx, props = find_peaks(y, prominence=float(np.max(y)) * 0.01 if y.size else 0.0)
            order = sorted(np.argsort(props["prominences"])[::-1][:top_n], key=lambda i: -props["prominences"][i])
            print(f"\n--- peaks ({xs['_array_key']}) top {min(top_n, len(order))} ---", file=sys.stderr)
            for i in order:
                print(f"{x[idx[i]]:12.4f}  amp={y[idx[i]]:12.5g}", file=sys.stderr)
        except Exception as exc:  # noqa: BLE001
            print(f"[--peaks] 加载失败 {xs.get('_array_uri')}: {exc}", file=sys.stderr)


def _cmd_run_skill(skill_name: str, session_id: str, params_json: str, question: str, show_peaks: bool = False) -> int:
    try:
        params = json.loads(params_json)
        if not isinstance(params, dict):
            print("--params 必须是 JSON object", file=sys.stderr)
            return 2
    except json.JSONDecodeError as exc:
        print(f"--params JSON 解析失败: {exc}", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        agent = SignalAgent(
            db=db, registry=get_skill_registry(), object_store=get_object_store()
        )
        try:
            response = agent.run_skill(
                session_id=session_id,
                skill_name=skill_name,
                diagnostic_question=question,
                parameters=params,
            )
        except ValueError as exc:
            print(json.dumps(
                {"status": "error", "error_class": "ValueError", "error": str(exc)},
                ensure_ascii=False,
                indent=2,
            ))
            return 1
        print(response.model_dump_json(indent=2))
        if show_peaks:
            _print_offloaded_peaks(response.model_dump(mode="json"))
        return 0 if response.status == "success" else 1
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="skill_cli",
        description="统一 skill CLI (CLAUDE.md 直接模式工具).",
    )
    parser.add_argument("skill_name", nargs="?", help="skill name (run 模式必填)")
    parser.add_argument("--session-id", help="diagnostic session id (run 模式必填)")
    parser.add_argument("--params", default="{}", help="skill parameters as JSON object")
    parser.add_argument("--question", default="cli", help="diagnostic question label")
    parser.add_argument("--list", action="store_true", help="列出所有 registered skill")
    parser.add_argument("--session-info", metavar="SESSION_ID", help="show session summary")
    parser.add_argument(
        "--build-context",
        metavar="SESSION_ID",
        help="跑 ContextAgent.build_context_reference (写入 theoretical_references)",
    )
    parser.add_argument(
        "--signal-id",
        help="--build-context 时绑定的 signal_id (可选, 默认 None 表示理论参照不绑信号)",
    )
    parser.add_argument("--peaks", action="store_true", help="run 模式: 就地加载 offload 的谱数组并打印 top 峰摘要 (stderr)")
    args = parser.parse_args()

    if args.list:
        return _cmd_list_skills()
    if args.session_info:
        return _cmd_session_info(args.session_info)
    if args.build_context:
        return _cmd_build_context(args.build_context, args.signal_id)

    if not args.skill_name or not args.session_id:
        parser.print_help(sys.stderr)
        print("\n错误: skill_name 和 --session-id 都必填 (除非用 --list / --session-info / --build-context)", file=sys.stderr)
        return 2

    return _cmd_run_skill(args.skill_name, args.session_id, args.params, args.question, show_peaks=args.peaks)


if __name__ == "__main__":
    sys.exit(main())
