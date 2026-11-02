from blackboard.blackboard import build_initial_blackboard
from reasoning.confidence_calibrator import calibrate_confidence
from reasoning.hypothesis_catalog import normalized_catalog


def test_hypothesis_catalog_is_normalized() -> None:
    catalog = normalized_catalog()
    names = {item.name for item in catalog}
    # E7 (2026-07-08): +input_shaft_or_sun_geometric_deviation, 14 → 15。
    # P1-1 后续 (2026-07-14): +planet_load_sharing_inequality (载荷分配不均), 15 → 16。
    assert len(catalog) == 16
    assert "distributed_gear_wear" in names
    assert "shaft_or_mechanical_modulation" in names
    assert "input_shaft_or_sun_geometric_deviation" in names
    assert "planet_load_sharing_inequality" in names
    assert round(sum(item.prior for item in catalog), 6) == 1.0


def test_confidence_calibration_thresholds() -> None:
    assert calibrate_confidence(0.8, contradiction_count=0, support_domain_count=2) == "high"
    assert calibrate_confidence(0.5, contradiction_count=1, support_domain_count=1) == "medium"
    assert calibrate_confidence(0.2, contradiction_count=0, support_domain_count=0) == "low"


def test_blackboard_stage4_fields_exist() -> None:
    blackboard = build_initial_blackboard("DS1", "A1", ["S1"], "goal")
    assert blackboard.hypothesis_ids == []
    assert blackboard.ranked_hypothesis_ids == []
    assert blackboard.contradiction_ids == []
