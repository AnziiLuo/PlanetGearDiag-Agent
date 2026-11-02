"""阶段 1 的 demo 数据脚本：生成一个 GMF + 边带的合成 CSV 并入库。

用途：
* 快速给 UI / API 提供一个可演示的 signal_id；
* 替代手工准备测试数据，让 ``test_stage1_full_flow.py`` 之外也能复用同一个 sample。

执行方式::

    python scripts/ingest_demo_signal.py
"""
from __future__ import annotations

import math
import asyncio
import tempfile
from pathlib import Path

from app.api.routes_assets import create_asset
from app.api.routes_upload import upload_signal
from app.dependencies import get_object_store
from db.database import SessionLocal
from schemas.asset_schema import AssetCreateRequest


def _build_demo_csv(target: Path, *, fs: int = 4096, duration_sec: float = 4.0) -> None:
    """写一段 GMF + sideband 的合成信号到 CSV 文件，供 demo 用。"""
    n = int(fs * duration_sec)
    center_hz = 656.25
    spacing_hz = 6.5625
    rows = ["ch1"]
    for i in range(n):
        t = i / fs
        value = (
            math.sin(2 * math.pi * center_hz * t)
            + 0.45 * math.sin(2 * math.pi * (center_hz - spacing_hz) * t)
            + 0.45 * math.sin(2 * math.pi * (center_hz + spacing_hz) * t)
        )
        rows.append(f"{value:.6f}")
    target.write_text("\n".join(rows) + "\n", encoding="utf-8")


def main() -> None:
    db = SessionLocal()
    try:
        asset = create_asset(
            AssetCreateRequest(
                asset_name="demo planetary rig",
                gearbox_type="single_stage_planetary",
                gear_config={
                    "sun_teeth": 28,
                    "planet_teeth": 36,
                    "ring_teeth": 100,
                    "planet_count": 4,
                    "fixed_member": "ring",
                    "input_member": "sun",
                    "output_member": "carrier",
                    "nominal_speed": {"member": "sun", "value": 1800.0, "unit": "rpm"},
                },
                sensors=[
                    {
                        "channel_name": "CH1",
                        "sensor_type": "accelerometer",
                        "position": "housing_radial",
                        "unit": "g",
                    }
                ],
            ),
            db=db,
        )
        print(f"created asset: {asset.asset_id}")

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "demo_gmf_sideband.csv"
            _build_demo_csv(csv_path)
            with csv_path.open("rb") as fh:
                from fastapi import UploadFile  # type: ignore[import-not-found]

                upload = UploadFile(filename=csv_path.name, file=fh)
                response = asyncio.run(upload_signal(
                    asset_id=asset.asset_id,
                    sampling_rate_hz=4096,
                    signal_unit="g",
                    channel_names='["CH1"]',
                    tachometer_available=False,
                    nominal_speed=None,
                    description="ingest_demo_signal.py output",
                    file=upload,
                    db=db,
                    store=get_object_store(),
                ))
        print(f"uploaded signal: {response.signal.signal_id}")
    finally:
        db.close()


if __name__ == "__main__":  # pragma: no cover
    main()
