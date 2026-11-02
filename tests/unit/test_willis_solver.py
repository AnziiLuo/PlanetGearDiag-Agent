from dsp.planetary import calculate_mesh_frequency, solve_simple_planetary
from schemas.gear_schema import GearConfigModel, NominalSpeed


def test_willis_solver_ring_fixed_sun_input() -> None:
    config = GearConfigModel(
        sun_teeth=28,
        planet_teeth=36,
        ring_teeth=100,
        planet_count=4,
        fixed_member="ring",
        input_member="sun",
        output_member="carrier",
        nominal_speed=NominalSpeed(member="sun", value=1800, unit="rpm"),
    )
    speeds = solve_simple_planetary(config)
    assert round(speeds["sun"], 3) == 30.0
    assert round(speeds["carrier"], 4) == 6.5625
    assert round(speeds["planet_spin"], 4) == -11.6667


def test_mesh_frequency_calculator() -> None:
    config = GearConfigModel(
        sun_teeth=28,
        planet_teeth=36,
        ring_teeth=100,
        planet_count=4,
        fixed_member="ring",
        input_member="sun",
        output_member="carrier",
        nominal_speed=NominalSpeed(member="sun", value=1800, unit="rpm"),
    )
    mesh = calculate_mesh_frequency(config, solve_simple_planetary(config), harmonic_count=3)
    assert round(mesh["value_hz"], 2) == 656.25
    assert len(mesh["harmonics_hz"]) == 3
