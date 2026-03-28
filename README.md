# AniStream Desktop

AniStream Desktop is a Windows-first anime desktop app built to be easy for normal users:

- No Git Bash
- No Scoop
- No terminal setup
- Search for an anime, pick an episode, click play
- Open episodes in the video player the user already has installed

This repo replaces the old binary-only workflow with a real source project that can be published on GitHub and built into a single Windows `.exe`.

## What Changed

The previous build depended on `ani-cli` plus Git Bash. This rewrite uses `anipy-api` directly, so the app can:

- search anime natively
- load episode lists natively
- resolve playable streams natively
- download episodes without a Bash dependency

To make playback work with regular Windows players, the app runs a small local stream proxy. That proxy adds the headers the source site expects, so users can play episodes in VLC, mpv, MPC-HC, MPC-BE, PotPlayer, or a custom player path they browse to.

## End User Install

For GitHub users, the easiest install flow is:

1. Open the repo `Releases` page.
2. Download `AniStream-Desktop-Setup.exe`.
3. Run the installer and follow the prompts.
4. Launch AniStream Desktop from the Start menu or desktop shortcut.
5. On first launch, pick the video player you already use if the app does not auto-detect it.

If someone prefers a portable build instead, the release can also include `AniStream-Desktop-windows.zip`.

## Developer Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .[dev]
```

Run the app:

```powershell
python -m anistream_desktop.main
```

Run tests:

```powershell
python -m pytest
```

Build a Windows executable:

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

The build output will be:

```text
dist\AniStream Desktop.exe
```

## GitHub Publishing

This repo includes a GitHub Actions workflow at [`.github/workflows/build-windows.yml`](.github/workflows/build-windows.yml).

- `workflow_dispatch` lets you build on demand
- pushing a tag like `v0.1.0` runs tests, builds the app, creates both a portable zip and a Windows installer, and publishes them to GitHub Releases

That gives end users a simple download page with a ready-to-install Windows build.

## Project Layout

```text
src/anistream_desktop/
  config.py
  downloads.py
  main.py
  player_detection.py
  proxy.py
  ui.py
tests/
build.ps1
installer/AniStreamDesktop.iss
pyproject.toml
```

## Notes

- The original `Ani-CLI Modern.exe` is left in the folder as a legacy build and is ignored by git.
- The current implementation targets Windows first because that is the easiest path to a friendly install experience for the users you described.
