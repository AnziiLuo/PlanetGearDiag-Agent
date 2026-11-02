from __future__ import annotations

from dataclasses import dataclass


@dataclass
class OrderParameters:
    samples_per_revolution: int
    order_max: float
    reference_member: str
    sources: dict[str, str]
    requires_phase_curve: bool = True


class OrderParameterBuilder:
    """Build order_spectrum / order_envelope_spectrum parameters per plan §10.4."""

    DEFAULT_SAMPLES_PER_REV = 1024
    MIN_SAMPLES_PER_REV = 256
    DEFAULT_ORDER_MAX = 100.0

    def build(
        self,
        context: dict[str, object],
        skill_name: str,
        user_overrides: dict[str, object] | None = None,
    ) -> OrderParameters:
        user_overrides = user_overrides or {}
        sources: dict[str, str] = {}

        if "samples_per_revolution" in user_overrides:
            spr = int(user_overrides["samples_per_revolution"])
            sources["samples_per_revolution"] = "user"
        else:
            spr = self.DEFAULT_SAMPLES_PER_REV
            speed_summary = (context.get("quality_state") or {}).get("speed_variation") or {}
            mean_rpm = speed_summary.get("mean_rpm") or 0.0
            if mean_rpm and mean_rpm < 200:
                spr = max(self.MIN_SAMPLES_PER_REV, spr // 2)
            sources["samples_per_revolution"] = "agent"

        if "order_max" in user_overrides:
            order_max = float(user_overrides["order_max"])
            sources["order_max"] = "user"
        else:
            gmf_orders = context.get("gmf_orders") or []
            top = max((float(o) for o in gmf_orders if o), default=0.0)
            if top > 0:
                order_max = min(spr / 2.0, top * 2.0)
                sources["order_max"] = "theoretical_reference"
            else:
                order_max = min(self.DEFAULT_ORDER_MAX, spr / 2.0)
                sources["order_max"] = "default"

        reference_member = str(
            user_overrides.get(
                "reference_member",
                context.get("default_reference_member", "input_member"),
            )
        )
        sources["reference_member"] = "user" if "reference_member" in user_overrides else "default"

        requires_phase_curve = not bool(
            (context.get("quality_state") or {}).get("phase_curve_available", False)
        )

        return OrderParameters(
            samples_per_revolution=spr,
            order_max=order_max,
            reference_member=reference_member,
            sources=sources,
            requires_phase_curve=requires_phase_curve,
        )
