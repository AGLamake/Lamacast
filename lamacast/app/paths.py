"""Where the app keeps its data and finds the web UI and the map pictures."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Beside the program nothing is written: an update replaces its whole folder."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "Lamacast"
    return Path.home() / ".local" / "share" / "lamacast"


def bundled(name: str, source_tree: Path) -> Path | None:
    """A folder packed into the built program, or its place in the source tree."""
    frozen = getattr(sys, "_MEIPASS", None)
    folder = Path(frozen) / name if frozen else source_tree
    return folder if folder.is_dir() else None


def ui_folder() -> Path | None:
    folder = bundled("ui", ROOT / "web" / "dist")
    return folder if folder and (folder / "index.html").is_file() else None


def maps_folder() -> Path | None:
    return bundled("maps", ROOT / "prototype" / "assets" / "tacmaps")
