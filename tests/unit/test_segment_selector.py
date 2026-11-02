from __future__ import annotations

from parameterization.segment_selector import SegmentSelector


def test_segment_selector_honours_user_segment():
    selector = SegmentSelector()
    out = selector.select(session_id="S1", signal_id="SIG1", skill_name="welch_psd", user_segment_id="SEG_USER")
    assert out.segment_id == "SEG_USER"
    assert out.source == "user"


def test_segment_selector_falls_back_when_no_segments():
    selector = SegmentSelector()
    out = selector.select(session_id="S1", signal_id="SIG1", skill_name="welch_psd", usable_segments=[])
    assert out.segment_id is None
    assert out.source == "default"


def test_segment_selector_returns_top_quality_for_repeatability():
    selector = SegmentSelector()
    segments = [
        {"segment_id": "A", "quality_score": 0.4},
        {"segment_id": "B", "quality_score": 0.9},
        {"segment_id": "C", "quality_score": 0.7},
    ]
    out = selector.select(
        session_id="S1",
        signal_id="SIG1",
        skill_name="welch_psd",
        question_type="multi_segment_repeatability",
        usable_segments=segments,
    )
    assert out.segment_id == "B"
    assert "C" in out.secondary_segment_ids
