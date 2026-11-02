"""Phase 1 nominal_speed 迁移: 验证 POST /api/signals/upload 接受 nominal_speed
multipart 字段并落到 signals.metadata_json, GET 返回的 SignalRecord 含此字段.

走 FastAPI TestClient 全链路: multipart/form-data → routes_upload → repo → metadata_json.
"""
from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient

from app.main import app


def _create_asset(client: TestClient) -> str:
    """走 POST /api/assets, 不预填 nominal_speed (Phase 1 转速跟信号走)."""
    resp = client.post(
        "/api/assets",
        json={
            "asset_name": "phase1-rig",
            "gearbox_type": "single_stage_planetary",
            "gear_config": {
                "sun_teeth": 34,
                "planet_teeth": 36,
                "ring_teeth": 106,
                "planet_count": 4,
                "fixed_member": "ring",
                "input_member": "sun",
            },
            "sensors": [],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["asset_id"]


def _csv_bytes() -> bytes:
    return b"ch1\n0.1\n0.2\n0.3\n0.4\n"


def test_upload_signal_carries_nominal_speed():
    client = TestClient(app)
    asset_id = _create_asset(client)

    resp = client.post(
        "/api/signals/upload",
        data={
            "asset_id": asset_id,
            "sampling_rate_hz": "20000",
            "signal_unit": "m/s^2",
            "channel_names": json.dumps(["ch1"]),
            "tachometer_available": "false",
            "description": "phase1 test",
            "nominal_speed": json.dumps(
                {"member": "sun", "value": 600.0, "unit": "rpm"}
            ),
        },
        files={"file": ("test.csv", io.BytesIO(_csv_bytes()), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    signal = resp.json()["signal"]
    assert signal["nominal_speed"] == {
        "member": "sun",
        "value": 600.0,
        "unit": "rpm",
    }

    # 二次 GET 该 signal, 确认从 DB 反序列化也带得回来
    signal_id = signal["signal_id"]
    get_resp = client.get(f"/api/signals/{signal_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["nominal_speed"]["value"] == 600.0


def test_upload_signal_without_nominal_speed_returns_null():
    """老前端不传 nominal_speed 字段, 后端应当接受并存 null."""
    client = TestClient(app)
    asset_id = _create_asset(client)

    resp = client.post(
        "/api/signals/upload",
        data={
            "asset_id": asset_id,
            "sampling_rate_hz": "20000",
            "signal_unit": "m/s^2",
            "channel_names": json.dumps(["ch1"]),
            "tachometer_available": "false",
        },
        files={"file": ("test.csv", io.BytesIO(_csv_bytes()), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["signal"]["nominal_speed"] is None


def test_upload_signal_rejects_malformed_nominal_speed():
    """传非法 JSON 应当拿 400 (而非 500)."""
    client = TestClient(app)
    asset_id = _create_asset(client)

    resp = client.post(
        "/api/signals/upload",
        data={
            "asset_id": asset_id,
            "sampling_rate_hz": "20000",
            "signal_unit": "m/s^2",
            "channel_names": json.dumps(["ch1"]),
            "tachometer_available": "false",
            "nominal_speed": "not-a-json-object",
        },
        files={"file": ("test.csv", io.BytesIO(_csv_bytes()), "text/csv")},
    )
    assert resp.status_code == 400
