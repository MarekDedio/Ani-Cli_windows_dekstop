from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
from typing import Any

APP_NAME = "AniStream Desktop"
APP_DIR_NAME = "AniStreamDesktop"


def default_download_dir() -> Path:
    return Path.home() / "Videos" / "AniStream Downloads"


def get_app_data_dir() -> Path:
    base_dir = os.getenv("LOCALAPPDATA")
    root = Path(base_dir) if base_dir else (Path.home() / ".anistream-desktop")
    path = root / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass(slots=True)
class AppSettings:
    download_dir: str = str(default_download_dir())
    preferred_player_path: str = ""
    preferred_player_name: str = ""
    preferred_language: str = "sub"
    preferred_quality: str = "Best"


class SettingsStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (get_app_data_dir() / "settings.json")

    def load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()

        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return AppSettings()

        defaults = asdict(AppSettings())
        merged: dict[str, Any] = {**defaults, **{k: v for k, v in raw.items() if k in defaults}}
        return AppSettings(**merged)

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
