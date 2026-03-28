from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Iterable


@dataclass(frozen=True, slots=True)
class PlayerCandidate:
    name: str
    path: Path


@dataclass(frozen=True, slots=True)
class PlayerPreset:
    name: str
    locations: tuple[str, ...]


KNOWN_PLAYERS: tuple[PlayerPreset, ...] = (
    PlayerPreset(
        "VLC",
        (
            "vlc",
            r"%ProgramFiles%\VideoLAN\VLC\vlc.exe",
            r"%ProgramFiles(x86)%\VideoLAN\VLC\vlc.exe",
        ),
    ),
    PlayerPreset(
        "mpv",
        (
            "mpv",
            r"%ProgramFiles%\mpv\mpv.exe",
            r"%LocalAppData%\Programs\mpv\mpv.exe",
        ),
    ),
    PlayerPreset(
        "mpv.net",
        (
            "mpvnet",
            r"%ProgramFiles%\mpv.net\mpvnet.exe",
            r"%LocalAppData%\Programs\mpv.net\mpvnet.exe",
        ),
    ),
    PlayerPreset(
        "MPC-HC",
        (
            "mpc-hc64",
            "mpc-hc",
            r"%ProgramFiles%\MPC-HC\mpc-hc64.exe",
            r"%ProgramFiles%\MPC-HC\mpc-hc.exe",
            r"%ProgramFiles(x86)%\MPC-HC\mpc-hc.exe",
        ),
    ),
    PlayerPreset(
        "MPC-BE",
        (
            "mpc-be64",
            "mpc-be",
            r"%ProgramFiles%\MPC-BE x64\mpc-be64.exe",
            r"%ProgramFiles%\MPC-BE\mpc-be64.exe",
            r"%ProgramFiles(x86)%\MPC-BE\mpc-be.exe",
        ),
    ),
    PlayerPreset(
        "PotPlayer",
        (
            "PotPlayerMini64",
            "PotPlayerMini",
            r"%ProgramFiles%\DAUM\PotPlayer\PotPlayerMini64.exe",
            r"%ProgramFiles(x86)%\DAUM\PotPlayer\PotPlayerMini.exe",
        ),
    ),
    PlayerPreset(
        "Windows Media Player",
        (
            r"%ProgramFiles(x86)%\Windows Media Player\wmplayer.exe",
            r"%ProgramFiles%\Windows Media Player\wmplayer.exe",
        ),
    ),
)


class PlayerLaunchError(RuntimeError):
    pass


def _expand_locations(locations: Iterable[str]) -> list[Path]:
    paths: list[Path] = []
    for location in locations:
        expanded = os.path.expandvars(location)
        if Path(expanded).suffix.lower() == ".exe":
            paths.append(Path(expanded))
            continue

        resolved = shutil.which(expanded)
        if resolved:
            paths.append(Path(resolved))
    return paths


def discover_players() -> list[PlayerCandidate]:
    discovered: list[PlayerCandidate] = []
    seen: set[str] = set()

    for preset in KNOWN_PLAYERS:
        for candidate_path in _expand_locations(preset.locations):
            resolved = candidate_path.expanduser()
            key = str(resolved).lower()
            if key in seen or not resolved.exists():
                continue
            seen.add(key)
            discovered.append(PlayerCandidate(name=preset.name, path=resolved))
    return discovered


def make_custom_candidate(path: str | Path) -> PlayerCandidate:
    resolved = Path(path).expanduser()
    return PlayerCandidate(name=f"Custom: {resolved.stem}", path=resolved)


def launch_player(player_path: str | Path, media_url: str) -> subprocess.Popen[bytes]:
    resolved = Path(player_path).expanduser()
    if not resolved.exists():
        raise PlayerLaunchError(f"Player was not found: {resolved}")

    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NO_WINDOW

    try:
        return subprocess.Popen(
            [str(resolved), media_url],
            creationflags=creationflags,
        )
    except OSError as exc:
        raise PlayerLaunchError(str(exc)) from exc
