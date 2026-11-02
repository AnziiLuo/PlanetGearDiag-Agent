from __future__ import annotations

import json
from pathlib import Path

import yaml

from rag.document_ingestion.document_loader import BaseDocumentLoader, LoadedDocument


class CaseRecordLoader(BaseDocumentLoader):
    """Loads structured case records (JSON or YAML).

    The full record dict is preserved in ``metadata['case_record']`` so the
    case card builder can construct CaseCard directly without re-parsing.
    """

    def can_load(self, path: Path) -> bool:
        return path.suffix.lower() in {".json", ".yaml", ".yml"}

    def load(self, path: Path) -> LoadedDocument:
        raw = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            record = json.loads(raw)
        else:
            record = yaml.safe_load(raw) or {}
        if not isinstance(record, dict):
            record = {"raw": record}

        narrative_parts: list[str] = []
        for key in ("fault_label", "operating_condition", "asset_type"):
            value = record.get(key)
            if value:
                narrative_parts.append(f"{key}: {value}")
        for key in ("observed_features", "effective_methods", "misleading_methods", "expert_notes"):
            values = record.get(key) or []
            if values:
                narrative_parts.append(f"{key}: " + "; ".join(str(v) for v in values))
        text_repr = "\n".join(narrative_parts) if narrative_parts else json.dumps(record, ensure_ascii=False)

        return LoadedDocument(
            text=text_repr,
            metadata={
                "filename": path.name,
                "document_type": "case_record",
                "case_record": record,
            },
        )
