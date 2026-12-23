"""Find ER0000.sl2 inside Steam's Proton prefixes."""

from __future__ import annotations

import re
from pathlib import Path

APP_ID = "1245620"
SAVE_GLOB = (
    f"steamapps/compatdata/{APP_ID}/pfx/drive_c/users/steamuser"
    "/AppData/Roaming/EldenRing/*/ER0000.sl2"
)
STEAM_ROOTS = (
    ".local/share/Steam",
    ".steam/steam",
    ".steam/root",
    ".var/app/com.valvesoftware.Steam/.local/share/Steam",
)


def steam_libraries(home: Path) -> list[Path]:
    """Steam's own folder plus every extra library, without duplicates."""
    libraries: dict[Path, None] = {}
    for root in (home / name for name in STEAM_ROOTS):
        if not root.is_dir():
            continue
        libraries[root.resolve()] = None
        try:
            text = (root / "steamapps/libraryfolders.vdf").read_text("utf-8", "replace")
        except OSError:
            continue
        for path in re.findall(r'"path"\s+"((?:[^"\\]|\\.)*)"', text):
            library = Path(re.sub(r"\\(.)", r"\1", path))
            if library.is_dir():
                libraries[library.resolve()] = None
    return list(libraries)


def find_saves(home: Path | None = None) -> list[Path]:
    found: dict[Path, None] = {}
    for library in steam_libraries(home or Path.home()):
        for path in sorted(library.glob(SAVE_GLOB)):
            found[path.resolve()] = None
    return list(found)
