from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TsaParameters:
    samples_per_cycle: int
    cycle_count: int | None
    reference_member: str
    sources: dict[str, str]


class TsaParameterBuilder:
    DEFAULT_SAMPLES_PER_CYCLE = 256

    def build(
        self,
        context: dict[str, object],
        skill_name: str,
        user_overrides: dict[str, object] | None = None,
    ) -> TsaParameters:
        user_overrides = user_overrides or {}
        sources: dict[str, str] = {}

        if "samples_per_cycle" in user_overrides:
            spc = int(user_overrides["samples_per_cycle"])
            sources["samples_per_cycle"] = "user"
        else:
            spc = self.DEFAULT_SAMPLES_PER_CYCLE
            sources["samples_per_cycle"] = "default"

        cycle_count = user_overrides.get("cycle_count")
        if cycle_count is None:
            duration = float(context.get("duration_sec") or 0.0)
            mean_rpm = float((context.get("quality_state") or {}).get("speed_variation", {}).get("mean_rpm") or 0.0)
            if duration > 0 and mean_rpm > 0:
                cycle_count = int(max(8, duration * mean_rpm / 60.0))
                sources["cycle_count"] = "agent"
            else:
                sources["cycle_count"] = "default"
        else:
            sources["cycle_count"] = "user"
            cycle_count = int(cycle_count)

        reference_member = str(
            user_overrides.get(
                "reference_member",
                context.get("default_reference_member", "input_member"),
            )
        )
        sources["reference_member"] = "user" if "reference_member" in user_overrides else "default"

        return TsaParameters(
            samples_per_cycle=spc,
            cycle_count=cycle_count,
            reference_member=reference_member,
            sources=sources,
        )
