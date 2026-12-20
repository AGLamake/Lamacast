"""Files the stream server hands out beside `/stream`: the built web UI and the map pictures."""

import mimetypes
from dataclasses import dataclass
from pathlib import Path

TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
}


@dataclass(frozen=True, slots=True)
class File:
    body: bytes
    content_type: str
    cache: str


class StaticFiles:
    """Maps URL prefixes to folders; nothing outside those folders can be asked for.

    `mounts` goes from a prefix such as `/maps/` to its folder; `/` serves `index.html` for
    the bare path. Vite names its assets by content, so they may be kept; the rest may not.
    """

    def __init__(self, mounts: dict[str, Path]) -> None:
        # The longest prefix first, so /maps/ wins over /.
        self._mounts = sorted(
            ((prefix, folder.resolve()) for prefix, folder in mounts.items()),
            key=lambda mount: -len(mount[0]),
        )

    def get(self, path: str) -> File | None:
        if path == "/":
            path = "/index.html"
        for prefix, folder in self._mounts:
            if path.startswith(prefix):
                return self._read(folder, path[len(prefix) :])
        return None

    def _read(self, folder: Path, name: str) -> File | None:
        if not name or "\\" in name or any(part in ("", ".", "..") for part in name.split("/")):
            return None
        file = (folder / name).resolve()
        if not file.is_relative_to(folder) or not file.is_file():
            return None
        content_type = TYPES.get(file.suffix) or mimetypes.guess_type(file.name)[0]
        cache = "max-age=31536000, immutable" if name.startswith("assets/") else "no-cache"
        return File(file.read_bytes(), content_type or "application/octet-stream", cache)
