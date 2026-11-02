from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SegmentSelectionResult:
    segment_id: str | None
    secondary_segment_ids: list[str]
    source: str
    reason: str


class SegmentSelector:
    """Pick the best usable_segment for the requested skill / question type.

    Rules:
      1. If user supplied a segment, honour it (source="user").
      2. If no segments are available, return None.
      3. For multi_segment_repeatability, return the top-3 quality segments.
      4. Otherwise, return the highest quality segment.
    """

    def __init__(self, segment_repository=None) -> None:
        self.segment_repository = segment_repository

    def select(
        self,
        session_id: str,
        signal_id: str,
        skill_name: str,
        question_type: str | None = None,
        user_segment_id: str | None = None,
        usable_segments: list[dict] | None = None,
    ) -> SegmentSelectionResult:
        if user_segment_id:
            return SegmentSelectionResult(
                segment_id=user_segment_id,
                secondary_segment_ids=[],
                source="user",
                reason="User-specified segment honoured.",
            )

        segments = usable_segments
        if segments is None and self.segment_repository is not None:
            segments = self._fetch_segments(session_id, signal_id)
        segments = segments or []

        if not segments:
            return SegmentSelectionResult(
                segment_id=None,
                secondary_segment_ids=[],
                source="default",
                reason="No usable segment is recorded; fall back to whole signal.",
            )

        ranked = sorted(segments, key=lambda s: s.get("quality_score", 0.0), reverse=True)
        if (question_type or "") == "multi_segment_repeatability":
            top = [s.get("segment_id") for s in ranked[:3] if s.get("segment_id")]
            primary = top[0] if top else None
            return SegmentSelectionResult(
                segment_id=primary,
                secondary_segment_ids=top[1:],
                source="usable_segment",
                reason="Multiple high-quality segments selected for repeatability check.",
            )

        primary = ranked[0]
        return SegmentSelectionResult(
            segment_id=primary.get("segment_id"),
            secondary_segment_ids=[],
            source="usable_segment",
            reason="Highest quality usable segment selected.",
        )

    def _fetch_segments(self, session_id: str, signal_id: str) -> list[dict]:
        repo = self.segment_repository
        method = getattr(repo, "list_by_signal_session", None)
        if method is None:
            return []
        rows = method(signal_id, session_id)
        out: list[dict] = []
        for row in rows or []:
            if hasattr(row, "model_dump"):
                out.append(row.model_dump())
            elif isinstance(row, dict):
                out.append(row)
        return out
