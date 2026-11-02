from data.ingestion.ingestion_pipeline import ingest_signal_file
from data.storage.local_store import LocalObjectStore
from db.repositories.asset_repository import AssetRepository
from db.repositories.signal_repository import SignalRepository
from core.ids import new_asset_id
from schemas.asset_schema import AssetCreateRequest
from schemas.signal_schema import SignalUploadMeta


def test_signal_upload(db_session, sample_asset_payload):
    asset = AssetRepository(db_session).create(new_asset_id(), AssetCreateRequest(**sample_asset_payload))
    store = LocalObjectStore("./object_store")
    raw = b"ch1\n0.1\n0.2\n0.3\n"
    meta = SignalUploadMeta(
        asset_id=asset.asset_id,
        sampling_rate_hz=1024,
        signal_unit="g",
        channel_names=["CH1"],
        tachometer_available=False,
        description="integration",
    )
    signal, metadata, preview = ingest_signal_file(meta=meta, uploaded_bytes=raw, filename="sig.csv", store=store)
    saved = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    assert saved.signal_id.startswith("SIG_")
    assert saved.file_format == "csv"
