"""test mesh frequency."""
import pytest

from dsp.planetary import calculate_mesh_frequency, solve_simple_planetary
from schemas.gear_schema import GearConfigModel, NominalSpeed


def _config():
    return GearConfigModel(sun_teeth=28, planet_teeth=36, ring_teeth=100, planet_count=4, fixed_member="ring", input_member="sun", output_member="carrier", nominal_speed=NominalSpeed(member="sun", value=1800, unit="rpm"))


def test_mesh_frequency_value_for_standard_topology():
    speeds = solve_simple_planetary(_config())
    mesh = calculate_mesh_frequency(_config(), speeds, harmonic_count=5)
    assert round(mesh["value_hz"], 2) == 656.25


def test_mesh_frequency_harmonics_count_matches_request():
    config = _config()
    speeds = solve_simple_planetary(config)
    assert len(calculate_mesh_frequency(config, speeds, harmonic_count=3)["harmonics_hz"]) == 3
    assert len(calculate_mesh_frequency(config, speeds, harmonic_count=5)["harmonics_hz"]) == 5


def test_mesh_frequency_raises_on_incomplete_config():
    with pytest.raises(ValueError):
        solve_simple_planetary(GearConfigModel(sun_teeth=None))
