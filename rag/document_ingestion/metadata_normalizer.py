from __future__ import annotations

from typing import Any

from schemas.document_schema import DocumentMetadata


_DOCUMENT_TYPE_ALIASES = {
    "papers": "paper",
    "research_paper": "paper",
    "method": "method_note",
    "method_paper": "method_note",
    "case": "case_record",
    "incident": "case_record",
    "maintenance": "maintenance_record",
}


class MetadataNormalizer:
    """Normalize free-form metadata into a DocumentMetadata schema.

    Light-weight rules: lower-case, alias mapping, casting list-like
    strings into lists. Anything that doesn't validate falls back to
    ``unknown`` so the rest of the pipeline keeps moving instead of crashing.
    """

    def normalize(self, raw: dict | None) -> DocumentMetadata:
        if not raw:
            return DocumentMetadata()
        cleaned = self._clean(raw)
        try:
            return DocumentMetadata.model_validate(cleaned)
        except Exception:
            safe = {k: v for k, v in cleaned.items() if k in DocumentMetadata.model_fields}
            return DocumentMetadata.model_validate(safe)

    def _clean(self, raw: dict) -> dict:
        out: dict[str, Any] = {}
        for key, value in raw.items():
            if value is None:
                continue
            if key == "document_type":
                value = _DOCUMENT_TYPE_ALIASES.get(str(value).lower(), str(value).lower())
            if key in {
                "asset_types",
                "fault_types",
                "methods",
                "signal_types",
                "operating_conditions",
                "gear_config_tags",
                "authors",
            }:
                value = self._as_list(value)
            out[key] = value
        return out

    @staticmethod
    def _as_list(value) -> list[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            if "," in value:
                return [v.strip() for v in value.split(",") if v.strip()]
            return [value.strip()] if value.strip() else []
        return [str(value)]
