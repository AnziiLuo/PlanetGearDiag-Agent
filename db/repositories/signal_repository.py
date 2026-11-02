from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import SignalModel
from schemas.gear_schema import NominalSpeed
from schemas.signal_schema import SignalRecord


class SignalRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, payload: SignalRecord, metadata: dict, preview: dict) -> SignalRecord:
        # Phase 1 nominal_speed 持久化: 走 metadata_json 不加列, 兼容老数据.
        merged_metadata = dict(metadata or {})
        if payload.nominal_speed is not None:
            merged_metadata["nominal_speed"] = payload.nominal_speed.model_dump(mode="json")
        model = SignalModel(
            signal_id=payload.signal_id,
            asset_id=payload.asset_id,
            file_uri=payload.file_uri,
            sampling_rate_hz=payload.sampling_rate_hz,
            signal_unit=payload.signal_unit,
            channel_names=payload.channel_names,
            channel_count=payload.channel_count,
            duration_sec=payload.duration_sec,
            file_format=payload.file_format,
            tachometer_available=payload.tachometer_available,
            description=payload.description,
            metadata_json=merged_metadata,
            preview_json=preview,
        )
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def get(self, signal_id: str) -> SignalRecord | None:
        model = self.db.get(SignalModel, signal_id)
        return self.to_schema(model) if model else None

    def update_nominal_speed(
        self, signal_id: str, nominal_speed: NominalSpeed, *, migrated_from: str | None = None
    ) -> SignalRecord | None:
        """A3 (PoC改进建议): 把标称转速落到 signal.metadata_json (asset 级迁移写一次)。

        JSON 列的原地 mutation 不被 SQLAlchemy 跟踪, 必须整体重赋值。
        """
        model = self.db.get(SignalModel, signal_id)
        if model is None:
            return None
        merged = dict(model.metadata_json or {})
        merged["nominal_speed"] = nominal_speed.model_dump(mode="json")
        if migrated_from:
            merged["nominal_speed_migrated_from"] = migrated_from
        model.metadata_json = merged
        self.db.commit()
        self.db.refresh(model)
        return self.to_schema(model)

    def list_by_asset(self, asset_id: str) -> list[SignalRecord]:
        rows = self.db.scalars(select(SignalModel).where(SignalModel.asset_id == asset_id)).all()
        return [self.to_schema(r) for r in rows]

    @staticmethod
    def to_schema(model: SignalModel) -> SignalRecord:
        nominal_speed: NominalSpeed | None = None
        raw_speed = (model.metadata_json or {}).get("nominal_speed")
        if isinstance(raw_speed, dict):
            try:
                nominal_speed = NominalSpeed.model_validate(raw_speed)
            except Exception:  # noqa: BLE001 — 老数据形状不对就跳过, 不阻塞读取
                nominal_speed = None
        return SignalRecord(
            signal_id=model.signal_id,
            asset_id=model.asset_id,
            file_uri=model.file_uri,
            sampling_rate_hz=model.sampling_rate_hz,
            signal_unit=model.signal_unit,
            channel_count=model.channel_count,
            duration_sec=model.duration_sec,
            file_format=model.file_format,
            channel_names=model.channel_names or [],
            tachometer_available=model.tachometer_available,
            description=model.description,
            filename=(model.metadata_json or {}).get("filename"),
            nominal_speed=nominal_speed,
        )
