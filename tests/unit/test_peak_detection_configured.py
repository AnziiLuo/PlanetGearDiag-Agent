from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace

from dsp.peaks import detect_peaks_configured
from schemas.peak_schema import PeakItem
from skills.evidence_builders.common import annotate_peaks_with_reference, summarize_reference_matches


def test_detect_peaks_configured_uses_prominence_pct() -> None:
    x_values = [float(i) for i in range(20)]
    y_values = [0.0] * 20
    y_values[5] = 10.0
    y_values[10] = 0.05
    y_values[15] = 8.0

    result = detect_peaks_configured(
        x_values,
        y_values,
        "peak_to_theory_matcher",
        domain="welch_psd",
        overrides={"min_distance_hz": 0.0},
    )

    assert result.info.min_prominence_pct == 1.5
    assert result.info.min_prominence == 0.15
    assert result.info.filtered_peak_count == 2
    assert [p.x_value for p in result.filtered_peaks] == [5.0, 15.0]


def test_summarize_reference_matches_groups_neighboring_peaks() -> None:
    peaks = [
        PeakItem(x_value=100.0, amplitude=1.0, matched_reference="GMF_5x", relative_error=0.01, source_skill="test"),
        PeakItem(x_value=101.0, amplitude=2.0, matched_reference="GMF_5x", relative_error=0.02, source_skill="test"),
        PeakItem(x_value=200.0, amplitude=3.0, matched_reference="GMF_4x", relative_error=0.01, source_skill="test"),
        PeakItem(x_value=300.0, amplitude=4.0, source_skill="test"),
    ]
    summary = summarize_reference_matches(deepcopy(peaks))

    assert summary["matched_peak_count"] == 3
    assert summary["unique_reference_count"] == 2
    grouped = {row["reference"]: row for row in summary["grouped_matches"]}  # type: ignore[index]
    assert grouped["GMF_5x"]["count"] == 2


def _planetary_reference():
    gmf = 514.8571428571429
    carrier = 4.857142857142857
    return SimpleNamespace(
        mesh_frequency=SimpleNamespace(
            value_hz=gmf,
            harmonics_hz=[gmf, 2.0 * gmf, 3.0 * gmf, 4.0 * gmf],
        ),
        sideband_candidates=[
            SimpleNamespace(name="carrier_frequency", value_hz=carrier),
            SimpleNamespace(name="sun_relative_to_carrier", value_hz=15.142857142857142),
        ],
    )


def test_sideband_aware_match_does_not_label_carrier_sideband_as_gmf() -> None:
    reference = _planetary_reference()
    peak = PeakItem(
        x_value=519.7142857142858,
        amplitude=10.0,
        prominence=10.0,
        source_skill="test",
    )

    annotate_peaks_with_reference(
        [peak],
        reference,
        tolerance_percent=2.0,
        frequency_resolution_hz=1.0,
        min_sideband_spacing_hz=4.857142857142857,
        center_tolerance_percent=0.5,
        sideband_guard_ratio=0.45,
        distinguish_gmf_sidebands=True,
        max_sideband_order=2,
    )

    assert peak.matched_reference == "GMF+carrier_frequency"
    assert peak.matched_reference_kind == "mesh_sideband"


def test_sideband_aware_match_keeps_exact_gmf_center() -> None:
    reference = _planetary_reference()
    peak = PeakItem(
        x_value=514.8571428571429,
        amplitude=10.0,
        prominence=10.0,
        source_skill="test",
    )

    annotate_peaks_with_reference(
        [peak],
        reference,
        tolerance_percent=2.0,
        frequency_resolution_hz=1.0,
        min_sideband_spacing_hz=4.857142857142857,
        center_tolerance_percent=0.5,
        sideband_guard_ratio=0.45,
        distinguish_gmf_sidebands=True,
        max_sideband_order=2,
    )

    assert peak.matched_reference == "GMF"
    assert peak.matched_reference_kind == "mesh_center"


def test_harmonic_sideband_tolerance_is_hz_capped() -> None:
    reference = _planetary_reference()
    gmf = reference.mesh_frequency.value_hz
    carrier = reference.sideband_candidates[0].value_hz
    peak = PeakItem(
        x_value=2.0 * gmf + carrier,
        amplitude=10.0,
        prominence=10.0,
        source_skill="test",
    )

    annotate_peaks_with_reference(
        [peak],
        reference,
        tolerance_percent=2.0,
        frequency_resolution_hz=1.0,
        min_sideband_spacing_hz=carrier,
        center_tolerance_percent=0.5,
        sideband_guard_ratio=0.45,
        distinguish_gmf_sidebands=True,
        max_sideband_order=2,
    )

    assert peak.matched_reference == "GMF_2x+carrier_frequency"
    assert peak.matched_reference_kind == "mesh_sideband"
    assert peak.match_tolerance_hz is not None
    assert peak.match_tolerance_hz < carrier / 2.0


def test_coarse_resolution_marks_match_quality_ambiguous() -> None:
    reference = _planetary_reference()
    peak = PeakItem(
        x_value=514.8571428571429,
        amplitude=10.0,
        prominence=10.0,
        source_skill="test",
    )

    annotate_peaks_with_reference(
        [peak],
        reference,
        tolerance_percent=2.0,
        frequency_resolution_hz=3.0,
        min_sideband_spacing_hz=4.857142857142857,
        center_tolerance_percent=0.5,
        sideband_guard_ratio=0.45,
        distinguish_gmf_sidebands=True,
        max_sideband_order=2,
    )

    assert peak.matched_reference == "GMF"
    assert peak.match_quality == "ambiguous_resolution"
