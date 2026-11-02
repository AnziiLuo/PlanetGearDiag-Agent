from core.ids import (
    new_asset_id,
    new_evidence_id,
    new_quality_report_id,
    new_reference_id,
    new_segment_id,
    new_session_id,
    new_signal_id,
    new_tachometer_id,
    new_tool_call_id,
)


def test_ids_prefix() -> None:
    assert new_asset_id().startswith("ASSET_")
    assert new_signal_id().startswith("SIG_")
    assert new_session_id().startswith("DS_")
    assert new_tool_call_id().startswith("TC_")
    assert new_evidence_id().startswith("EV_")
    assert new_reference_id().startswith("REF_")
    assert new_quality_report_id().startswith("QR_")
    assert new_segment_id().startswith("SEG_")
    assert new_tachometer_id().startswith("TACH_")
