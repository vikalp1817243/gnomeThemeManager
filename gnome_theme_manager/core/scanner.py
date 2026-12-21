"""Scan installed GTK themes, Shell themes, Icons, Cursors, Fonts, and Wallpapers."""

from __future__ import annotations

import configparser
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .installer import (
    LEGACY_ICONS_DIR,
    LEGACY_THEMES_DIR,
    SYSTEM_ICONS_DIR,
    SYSTEM_THEMES_DIR,
    USER_BACKGROUNDS_DIR,
    USER_FONTS_DIR,
    USER_ICONS_DIR,
    USER_THEMES_DIR,
)

SYSTEM_BACKGROUNDS_DIR = Path("/usr/share/backgrounds")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass
class InstalledTheme:
    name: str
    path: Path
    is_user: bool
    has_gtk3: bool = False
    has_gtk4: bool = False
    has_shell: bool = False


@dataclass
class InstalledIconTheme:
    name: str
    display_name: str
    path: Path
    is_user: bool
    has_icons: bool = False
    has_cursors: bool = False


@dataclass
class InstalledWallpaper:
    name: str
    path: Path
    is_user: bool


def _is_user_path(p: Path) -> bool:
    home = str(Path.home().resolve())
    try:
        return str(p.resolve()).startswith(home)
    except Exception:
        return str(p).startswith(str(Path.home()))


def scan_gtk_themes() -> list[InstalledTheme]:
    """Return all installed GTK & GNOME Shell themes, preferring user themes on name collision."""
    search_dirs = [USER_THEMES_DIR, LEGACY_THEMES_DIR, SYSTEM_THEMES_DIR]
    found: dict[str, InstalledTheme] = {}

    for base in search_dirs:
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            has_gtk3 = (entry / "gtk-3.0").is_dir()
            has_gtk4 = (entry / "gtk-4.0").is_dir()
            has_shell = (entry / "gnome-shell").is_dir()
            has_index = (entry / "index.theme").is_file()
            if not (has_gtk3 or has_gtk4 or has_shell or has_index):
                continue
            if entry.name not in found:
                found[entry.name] = InstalledTheme(
                    name=entry.name,
                    path=entry,
                    is_user=_is_user_path(entry),
                    has_gtk3=has_gtk3,
                    has_gtk4=has_gtk4,
                    has_shell=has_shell,
                )

    return sorted(found.values(), key=lambda t: t.name.lower())


def scan_icon_and_cursor_themes() -> tuple[list[InstalledIconTheme], list[InstalledIconTheme]]:
    """Return (icon_themes, cursor_themes)."""
    search_dirs = [USER_ICONS_DIR, LEGACY_ICONS_DIR, SYSTEM_ICONS_DIR]
    seen: dict[str, InstalledIconTheme] = {}

    for base in search_dirs:
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if not entry.is_dir() or entry.name.startswith(".") or entry.name == "default":
                continue

            index_file = entry / "index.theme"
            has_cursors = (entry / "cursors").is_dir() or (entry / "cursor.theme").is_file()
            has_icons = False
            display_name = entry.name

            if index_file.is_file():
                cp = configparser.ConfigParser(interpolation=None, strict=False)
                try:
                    cp.read_string(index_file.read_text(encoding="utf-8", errors="replace"))
                    if cp.has_section("Icon Theme"):
                        display_name = cp.get("Icon Theme", "Name", fallback=entry.name).strip() or entry.name
                        dirs = cp.get("Icon Theme", "Directories", fallback="").strip()
                        hidden = cp.get("Icon Theme", "Hidden", fallback="false").strip().lower() == "true"
                        if dirs and not hidden:
                            has_icons = True
                except Exception:
                    pass

            if not (has_icons or has_cursors):
                continue

            if entry.name not in seen:
                seen[entry.name] = InstalledIconTheme(
                    name=entry.name,
                    display_name=display_name,
                    path=entry,
                    is_user=_is_user_path(entry),
                    has_icons=has_icons,
                    has_cursors=has_cursors,
                )

    icons = sorted([t for t in seen.values() if t.has_icons], key=lambda t: t.name.lower())
    cursors = sorted([t for t in seen.values() if t.has_cursors], key=lambda t: t.name.lower())
    return icons, cursors


def find_icon_preview(icon_dir: Path) -> Path | None:
    """Find a representative folder or app icon file inside an icon theme directory."""
    candidates = [
        "places/scalable/folder.svg",
        "scalable/places/folder.svg",
        "places/48/folder.svg",
        "48x48/places/folder.svg",
        "48x48/places/folder.png",
        "places/64/folder.svg",
        "64x64/places/folder.svg",
        "apps/scalable/system-file-manager.svg",
        "scalable/apps/system-file-manager.svg",
        "48x48/apps/system-file-manager.png",
    ]
    for rel in candidates:
        p = icon_dir / rel
        if p.is_file():
            return p
    # Fallback: quick shallow scan for folder.*
    for pat in ("*/places/folder.*", "*/*/places/folder.*", "places/*/folder.*"):
        for match in icon_dir.glob(pat):
            if match.is_file():
                return match
    return None


def scan_fonts() -> list[str]:
    """Return sorted list of available font family names using fc-list."""
    try:
        res = subprocess.run(
            ["fc-list", ":", "family"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode != 0:
            return []
        families: set[str] = set()
        for line in res.stdout.splitlines():
            for part in line.split(","):
                name = part.strip()
                if name:
                    families.add(name)
        return sorted(families, key=str.lower)
    except Exception:
        return []


def scan_user_font_folders() -> list[Path]:
    """Return user-installed font folders/files in ~/.local/share/fonts."""
    if not USER_FONTS_DIR.is_dir():
        return []
    return sorted(USER_FONTS_DIR.iterdir(), key=lambda p: p.name.lower())


def scan_wallpapers() -> list[InstalledWallpaper]:
    """Return user and system wallpapers."""
    results: list[InstalledWallpaper] = []
    seen_paths: set[Path] = set()

    for base, is_user in [(USER_BACKGROUNDS_DIR, True), (SYSTEM_BACKGROUNDS_DIR, False)]:
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
                resolved = p.resolve()
                if resolved not in seen_paths:
                    seen_paths.add(resolved)
                    results.append(InstalledWallpaper(name=p.stem, path=p, is_user=is_user))

    return results
