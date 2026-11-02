from app.api.routes_assets import create_asset
from schemas.asset_schema import AssetCreateRequest


def test_create_asset(db_session, sample_asset_payload):
    out = create_asset(AssetCreateRequest(**sample_asset_payload), db=db_session)
    assert out.asset_id.startswith("ASSET_")
    assert out.asset_name == sample_asset_payload["asset_name"]
