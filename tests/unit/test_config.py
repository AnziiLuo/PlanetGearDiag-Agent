from core.config import get_settings, load_yaml_config


def test_settings_loaded() -> None:
    s = get_settings()
    assert s.app_name
    assert s.database_url


def test_yaml_loaded() -> None:
    y = load_yaml_config()
    assert y.ids.asset_prefix == "ASSET"
