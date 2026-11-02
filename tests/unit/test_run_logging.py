from __future__ import annotations

import logging
import threading
from types import SimpleNamespace

from core.run_logging import capture_agentic_run_logs, record_run_report


def test_run_log_captures_worker_prompts_without_other_threads(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("core.run_logging.get_settings", lambda: SimpleNamespace(artifact_root=tmp_path / "artifacts"))
    logger = logging.getLogger("llm.calls")
    original_level = logger.level
    logger.setLevel(logging.INFO)
    try:
        with capture_agentic_run_logs("DS_test", "AGR_test") as path:
            logger.info("prompt: full text")
            other = threading.Thread(target=lambda: logger.info("other run prompt"))
            other.start()
            other.join()
            logger.info("response: full text")
        content = path.read_text(encoding="utf-8")
        assert "prompt: full text" in content
        assert "response: full text" in content
        assert "other run prompt" not in content
        assert path.parent.name == "AGR_test"
        assert path.parent.parent.parent.name == "DS_test"
    finally:
        logger.setLevel(original_level)


def test_report_manifest_links_run_and_report(tmp_path, monkeypatch):
    import json

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("core.run_logging.get_settings", lambda: SimpleNamespace(artifact_root=tmp_path / "artifacts"))
    record_run_report("DS_test", "AGR_test", "REPORT_test", tmp_path / "report.md")
    manifest_path = tmp_path / "artifacts" / "DS_test" / "agent_runs" / "AGR_test" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["session_id"] == "DS_test"
    assert manifest["agent_run_id"] == "AGR_test"
    assert manifest["reports"][0]["report_id"] == "REPORT_test"
    record_run_report("DS_test", "AGR_test", "REPORT_test", tmp_path / "report.md")
    assert len(json.loads(manifest_path.read_text(encoding="utf-8"))["reports"]) == 1
