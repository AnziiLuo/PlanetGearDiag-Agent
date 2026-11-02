from skills.data_quality.signal_profile import SignalProfileSkill
from skills.registry import SkillRegistry
from app.dependencies import get_skill_registry


def test_registry() -> None:
    reg = SkillRegistry()
    reg.register(SignalProfileSkill())
    assert reg.get("signal_profile") is not None
    cards = reg.list_action_cards()
    assert cards[0]["name"] == "signal_profile"


def test_global_registry_includes_advanced_stage7_skills() -> None:
    names = {card["name"] for card in get_skill_registry().list_action_cards()}
    assert "outlier_scan" in names
    assert "channel_consistency_check" in names
    assert "fault_frequency_calculator" in names
    assert "bearing_frequency_calculator" in names
    assert "baseline_compare" in names
    assert "robust_anomaly_score" in names
    assert "change_point_detector" in names
    assert "trend_analyzer" in names
    assert "resonance_demodulation" in names
    assert "computed_order_tracking" in names
    assert "tacholess_order_tracking" in names
    assert "vold_kalman_filter" in names
    assert "planetary_tsa" in names
    assert "stft_spectrogram" in names
    assert "cyclic_autocorrelation" in names
    assert "multi_channel_coherence" in names
    assert "adaptive_denoising" in names


def test_global_registry_excludes_deterministic_preflight_skills() -> None:
    """The 3 retained context skills are deterministic preflight (run inside
    start_session_atomic); they must not appear in the LLM-visible registry,
    and the 3 removed ones must also be gone."""
    names = {card["name"] for card in get_skill_registry().list_action_cards()}
    # 3 retained but moved out of LLM registry
    assert "metadata_validator" not in names
    assert "unit_converter" not in names
    assert "operating_condition_parser" not in names
    # 3 deleted entirely
    assert "asset_context_builder" not in names
    assert "unit_consistency_check" not in names
    assert "sensor_layout_parser" not in names
