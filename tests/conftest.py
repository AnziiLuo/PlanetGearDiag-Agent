"""Isolated test database and storage, independent of user .env settings."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

_SCRATCH_ROOT = Path(__file__).resolve().parents[1] / ".test-runtime"
_SCRATCH_ROOT.mkdir(exist_ok=True)
os.environ["TMP"] = os.environ["TEMP"] = str(_SCRATCH_ROOT)
tempfile.tempdir = str(_SCRATCH_ROOT)
_TEST_STORAGE = tempfile.TemporaryDirectory(
    prefix="planetgear-tests-", dir=_SCRATCH_ROOT, ignore_cleanup_errors=True
)
_TEST_ROOT = Path(_TEST_STORAGE.name)
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_ROOT / 'test.db').as_posix()}"
os.environ["ARTIFACT_ROOT"] = str(_TEST_ROOT / "artifacts")
os.environ["OBJECT_STORE_ROOT"] = str(_TEST_ROOT / "object_store")
os.environ["LLM_LOG_DISABLE"] = "1"
os.environ["AGENTIC_DEFAULT_PROVIDER"] = "mock"

from core.config import get_settings
from db.database import Base, SessionLocal, engine
import db.models  # noqa: F401


def pytest_configure(config):
    if config.option.basetemp is None:
        config.option.basetemp = str(_TEST_ROOT / "pytest")


def pytest_unconfigure(config):
    from sqlalchemy.orm import close_all_sessions

    close_all_sessions()
    engine.dispose()
    _TEST_STORAGE.cleanup()


@pytest.fixture(scope="session", autouse=True)
def _test_storage_lifecycle():
    try:
        yield
    finally:
        engine.dispose()
        _TEST_STORAGE.cleanup()


@pytest.fixture(autouse=True)
def reset_environment():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    settings = get_settings()
    for directory in (settings.artifact_root, settings.object_store_root):
        Path(directory).mkdir(parents=True, exist_ok=True)
    yield
    for directory in (settings.artifact_root, settings.object_store_root):
        target = Path(directory).resolve()
        if not target.is_relative_to(_TEST_ROOT.resolve()):
            raise RuntimeError(f"Refusing to clean a non-test directory: {target}")
        shutil.rmtree(target, ignore_errors=True)


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def sample_asset_payload() -> dict[str, object]:
    return {
        "asset_name": "PG test rig A",
        "gearbox_type": "single_stage_planetary",
        "gear_config": {
            "sun_teeth": 28,
            "planet_teeth": 36,
            "ring_teeth": 100,
            "planet_count": 4,
            "fixed_member": "ring",
            "input_member": "sun",
            "output_member": "carrier",
        },
        "sensors": [
            {
                "channel_name": "CH1",
                "sensor_type": "accelerometer",
                "position": "housing_radial",
                "unit": "g",
            }
        ],
    }
