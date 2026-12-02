"""Where Studio's files live, whether it runs from source or as DrayspoStudio.exe."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# True inside the PyInstaller build (DrayspoStudio.exe).
FROZEN: bool = bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """The folder holding Studio's bundled files (VERSION, icons, splash frames)."""
    if FROZEN:
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def resource(*parts: str) -> Path:
    return app_dir().joinpath(*parts)


def data_dir() -> Path:
    """Your draft, settings and media. Overridable for tests."""
    env = os.environ.get("DRAYSPO_STUDIO_HOME")
    return Path(env) if env else Path.home() / ".drayspo-studio"


def install_dir() -> Path | None:
    """The folder DrayspoStudio.exe runs from, or None when running from source."""
    return Path(sys.executable).resolve().parent if FROZEN else None


def read_version() -> str:
    try:
        return (app_dir() / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


def extend_path(home: Path | None = None, localappdata: str | None = None) -> None:
    """Put Bun's and winget's folders on PATH, as start-studio.bat did, so Preview finds them."""
    home = Path(home) if home else Path.home()
    lad = localappdata if localappdata is not None else os.environ.get("LOCALAPPDATA", "")
    extra = [home / ".bun" / "bin"]
    if lad:
        extra.append(Path(lad) / "Microsoft" / "WinGet" / "Links")
    current = os.environ.get("PATH", "").split(os.pathsep)
    add = [str(p) for p in extra if p.is_dir() and str(p) not in current]
    if add:
        os.environ["PATH"] = os.pathsep.join(add + current)
