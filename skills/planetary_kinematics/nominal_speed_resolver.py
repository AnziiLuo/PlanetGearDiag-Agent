from __future__ import annotations

from dataclasses import dataclass

from schemas.gear_schema import NominalSpeed
from skills.base_skill import SkillExecutionContext


@dataclass
class ResolvedNominalSpeed:
    nominal_speed: NominalSpeed | None
    source: str  # "signal" | "asset" | "missing"
    source_path: str | None
    signal_id: str | None
    asset_id: str | None
    fallback_used: bool
    asset_nominal_speed_present: bool
    signal_nominal_speed_present: bool
    warning: str | None = None

    def to_observed(self) -> dict[str, object]:
        return {
            "nominal_speed": self.nominal_speed.model_dump(mode="json") if self.nominal_speed else None,
            "nominal_speed_source": self.source,
            "nominal_speed_source_path": self.source_path,
            "nominal_speed_signal_id": self.signal_id,
            "nominal_speed_asset_id": self.asset_id,
            "legacy_asset_nominal_speed_fallback_used": self.fallback_used,
            "asset_nominal_speed_present": self.asset_nominal_speed_present,
            "signal_nominal_speed_present": self.signal_nominal_speed_present,
            "nominal_speed_warning": self.warning,
        }


def resolve_nominal_speed_with_source(
    context: SkillExecutionContext,
    parameters: dict[str, object],
) -> ResolvedNominalSpeed:
    asset = context.repositories["asset_repository"].get(context.asset_id)
    asset_speed = asset.gear_config.nominal_speed if asset is not None and asset.gear_config is not None else None
    signal_id = parameters.get("signal_id") or (context.signal_ids[0] if context.signal_ids else None)
    signal_speed = None
    if signal_id and "signal_repository" in context.repositories:
        signal = context.repositories["signal_repository"].get(str(signal_id))
        if signal is not None:
            signal_speed = signal.nominal_speed

    if signal_speed is not None:
        return ResolvedNominalSpeed(
            nominal_speed=signal_speed,
            source="signal",
            source_path="signals.metadata_json.nominal_speed",
            signal_id=str(signal_id) if signal_id else None,
            asset_id=context.asset_id,
            fallback_used=False,
            asset_nominal_speed_present=asset_speed is not None,
            signal_nominal_speed_present=True,
        )
    if asset_speed is not None:
        return ResolvedNominalSpeed(
            nominal_speed=asset_speed,
            source="asset",
            source_path="assets.gear_config.nominal_speed",
            signal_id=str(signal_id) if signal_id else None,
            asset_id=context.asset_id,
            fallback_used=True,
            asset_nominal_speed_present=True,
            signal_nominal_speed_present=False,
            warning="Using legacy asset-level nominal_speed fallback; speed should belong to signal metadata.",
        )
    return ResolvedNominalSpeed(
        nominal_speed=None,
        source="missing",
        source_path=None,
        signal_id=str(signal_id) if signal_id else None,
        asset_id=context.asset_id,
        fallback_used=False,
        asset_nominal_speed_present=False,
        signal_nominal_speed_present=False,
        warning="nominal_speed missing from both signal metadata and legacy asset gear_config.",
    )
