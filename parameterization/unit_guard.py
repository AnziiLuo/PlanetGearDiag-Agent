from __future__ import annotations


_HZ_PER_RPM = 1.0 / 60.0


class UnitGuard:
    """Convert kinematic values to Hz and assert sane physical units."""

    @staticmethod
    def normalize_to_hz(value: float, unit: str | None) -> float:
        if value is None:
            raise ValueError("value is None")
        unit_clean = (unit or "").lower().strip()
        if unit_clean in {"hz", "1/s", "s-1", ""}:
            return float(value)
        if unit_clean in {"rpm", "rev/min"}:
            return float(value) * _HZ_PER_RPM
        if unit_clean in {"rps", "rev/s"}:
            return float(value)
        if unit_clean in {"rad/s", "rad_per_sec", "rad/sec"}:
            from math import pi

            return float(value) / (2.0 * pi)
        raise ValueError(f"Unsupported speed unit '{unit}'.")

    @staticmethod
    def assert_hz(value: float, name: str = "frequency") -> None:
        if not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{name} must be a non-negative number in Hz.")

    @staticmethod
    def is_known_signal_unit(unit: str | None) -> bool:
        if not unit:
            return False
        return unit.lower().strip() in {"g", "m/s2", "m/s^2", "ms-2", "m/s**2", "v", "mv", "eu"}
