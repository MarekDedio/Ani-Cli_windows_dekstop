from __future__ import annotations

from pathlib import Path
import re
from typing import Callable, Iterable

from anipy_api.anime import Anime
from anipy_api.download import Downloader
from anipy_api.provider.base import LanguageTypeEnum


ProgressCallback = Callable[[float], None]
StatusCallback = Callable[[str], None]

INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(value: str) -> str:
    cleaned = INVALID_FILENAME.sub("", value).strip()
    return cleaned.rstrip(". ") or "Anime"


def format_episode_label(episode: int | float) -> str:
    if isinstance(episode, float) and episode.is_integer():
        return str(int(episode))
    return str(episode)


def build_download_stem(root: Path, anime_name: str, episode: int | float) -> Path:
    safe_name = sanitize_filename(anime_name)
    safe_episode = sanitize_filename(format_episode_label(episode))
    return root / safe_name / f"{safe_name} - Episode {safe_episode}"


def resolve_quality(option: str) -> int | None:
    if option == "Best":
        return None
    try:
        return int(option)
    except ValueError:
        return None


def download_episodes(
    anime: Anime,
    episodes: Iterable[int | float],
    language: LanguageTypeEnum,
    quality_option: str,
    download_root: Path,
    progress_callback: ProgressCallback,
    status_callback: StatusCallback,
) -> list[Path]:
    selected_episodes = list(episodes)
    if not selected_episodes:
        return []

    preferred_quality = resolve_quality(quality_option)
    downloaded_paths: list[Path] = []

    for episode_index, episode in enumerate(selected_episodes, start=1):
        total = len(selected_episodes)
        status_callback(f"Resolving episode {format_episode_label(episode)} ({episode_index}/{total})...")
        stream = anime.get_video(episode, language, preferred_quality=preferred_quality)
        if stream is None:
            raise RuntimeError(f"No playable stream was found for episode {format_episode_label(episode)}.")

        def info_callback(message: str, episode_value: int | float = episode) -> None:
            status_callback(f"Episode {format_episode_label(episode_value)}: {message}")

        def per_episode_progress(percent: float, current_index: int = episode_index) -> None:
            overall = ((current_index - 1) + (percent / 100.0)) / total * 100.0
            progress_callback(overall)

        downloader = Downloader(
            progress_callback=per_episode_progress,
            info_callback=info_callback,
            soft_error_callback=info_callback,
        )
        target_stem = build_download_stem(download_root, anime.name, episode)
        downloaded_paths.append(downloader.download(stream, target_stem))
        progress_callback((episode_index / total) * 100.0)
        status_callback(f"Finished episode {format_episode_label(episode)} ({episode_index}/{total}).")

    return downloaded_paths
