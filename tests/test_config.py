from pathlib import Path

from anistream_desktop.config import AppSettings, SettingsStore


def test_settings_store_returns_defaults_for_missing_file(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "missing.json")
    settings = store.load()

    assert isinstance(settings, AppSettings)
    assert settings.preferred_quality == "Best"
    assert settings.preferred_language == "sub"


def test_settings_store_round_trip(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    store = SettingsStore(settings_path)
    original = AppSettings(
        download_dir="D:/Anime",
        preferred_player_path="C:/Apps/vlc.exe",
        preferred_player_name="VLC",
        preferred_language="dub",
        preferred_quality="720",
    )

    store.save(original)
    loaded = store.load()

    assert loaded == original
