"""Capture one agentic worker thread's backend and LLM logs in its own file."""

from __future__ import annotations

import logging
import json
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from core.config import get_settings


class _WorkerThreadFilter(logging.Filter):
    def __init__(self, thread_id: int) -> None:
        super().__init__()
        self.thread_id = thread_id

    def filter(self, record: logging.LogRecord) -> bool:
        return record.thread == self.thread_id


def agentic_run_artifact_dir(session_id: str, agent_run_id: str) -> Path:
    return Path(get_settings().artifact_root) / session_id / "agent_runs" / agent_run_id


def record_run_report(session_id: str, agent_run_id: str, report_id: str, markdown_path: Path | None) -> None:
    """Keep a stable report-to-run pointer alongside the trace and full prompts."""
    run_dir = agentic_run_artifact_dir(session_id, agent_run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = run_dir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"session_id": session_id, "agent_run_id": agent_run_id, "reports": []}
    if not any(item.get("report_id") == report_id for item in manifest["reports"]):
        manifest["reports"].append({
            "report_id": report_id,
            "markdown_path": str(markdown_path) if markdown_path else None,
            "export_directory": str(Path(get_settings().artifact_root) / session_id / "report_export"),
        })
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@contextmanager
def capture_agentic_run_logs(session_id: str, agent_run_id: str) -> Iterator[Path]:
    """Write this run's worker logs, including full LLM prompts, to a separate file."""
    log_path = agentic_run_artifact_dir(session_id, agent_run_id) / "backend.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    handler.addFilter(_WorkerThreadFilter(threading.get_ident()))
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    try:
        yield log_path
    finally:
        root_logger.removeHandler(handler)
        handler.close()
