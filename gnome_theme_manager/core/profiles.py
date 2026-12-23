"""Save, load, apply, export, and import complete GNOME theme profiles."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

from . import gsettings
from .installer import (
    apply_gtk4_override,
    clear_default_cursor_inherits,
    clear_gtk4_override,
    get_gtk4_override_theme,
    persist_wallpaper_for_profile,
)
from .scanner import scan_gtk_themes, scan_icon_and_cursor_themes

PROFILES_DIR = Path.home() / ".config" / "gnome-theme-manager" / "profiles"
USER_DEFAULT_SLUG = "User_Default"


@dataclass
class ThemeProfile:
    name: str
    created_at: str = ""
    gtk_theme: str = ""
    shell_theme: str = ""
    gtk4_override_theme: str = ""
    icon_theme: str = ""
    cursor_theme: str = ""
    cursor_size: int = 24
    color_scheme: str = "default"
    accent_color: str = "blue"
    interface_font: str = ""
    document_font: str = ""
    monospace_font: str = ""
    text_scaling: float = 1.0
    wallpaper_uri: str = ""


_PROFILE_FIELDS = {f.name for f in fields(ThemeProfile)}


def _sanitize_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name.strip()).strip("_")
    return cleaned or "profile"


def _profile_from_dict(data: dict) -> ThemeProfile:
    filtered = {k: v for k, v in data.items() if k in _PROFILE_FIELDS}
    if "name" not in filtered or not str(filtered["name"]).strip():
        filtered["name"] = "Imported Profile"
    return ThemeProfile(**filtered)


def capture_current_profile(name: str) -> ThemeProfile:
    raw_wall = gsettings.get_wallpaper(dark=False)
    try:
        persisted_wall = persist_wallpaper_for_profile(raw_wall)
    except Exception:
        persisted_wall = raw_wall
    return ThemeProfile(
        name=name.strip() or "Untitled Profile",
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        gtk_theme=gsettings.get_gtk_theme(),
        shell_theme=gsettings.get_shell_theme(),
        gtk4_override_theme=get_gtk4_override_theme() or "",
        icon_theme=gsettings.get_icon_theme(),
        cursor_theme=gsettings.get_cursor_theme(),
        cursor_size=gsettings.get_cursor_size(),
        color_scheme=gsettings.get_color_scheme(),
        accent_color=gsettings.get_accent_color(),
        interface_font=gsettings.get_interface_font(),
        document_font=gsettings.get_document_font(),
        monospace_font=gsettings.get_monospace_font(),
        text_scaling=gsettings.get_text_scaling(),
        wallpaper_uri=persisted_wall,
    )


def save_profile(profile: ThemeProfile) -> Path:
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    if profile.wallpaper_uri:
        try:
            profile.wallpaper_uri = persist_wallpaper_for_profile(profile.wallpaper_uri)
        except Exception:
            pass
    slug = _sanitize_name(profile.name)
    path = PROFILES_DIR / f"{slug}.json"
    path.write_text(json.dumps(asdict(profile), indent=2), encoding="utf-8")
    return path


def get_user_default_path() -> Path:
    return PROFILES_DIR / f"{USER_DEFAULT_SLUG}.json"


def ensure_user_default_profile(force: bool = False) -> tuple[Path, ThemeProfile, bool]:
    """Ensure the user's pre-existing customized setup is saved as 'User Default'.

    Returns (path, profile, created_now). Does not overwrite an existing User Default
    unless force=True.
    """
    target = get_user_default_path()
    if target.is_file() and not force:
        try:
            return target, load_profile(target), False
        except Exception:
            pass
    prof = capture_current_profile("User Default")
    saved = save_profile(prof)
    return saved, prof, True


def get_user_default_profile() -> Optional[ThemeProfile]:
    target = get_user_default_path()
    if not target.is_file():
        return None
    try:
        return load_profile(target)
    except Exception:
        return None


def list_profiles() -> list[tuple[Path, ThemeProfile]]:
    if not PROFILES_DIR.is_dir():
        return []
    items: list[tuple[Path, ThemeProfile]] = []
    for p in sorted(PROFILES_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                items.append((p, _profile_from_dict(data)))
        except Exception:
            continue
    return items


def load_profile(path: Path) -> ThemeProfile:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid profile JSON format.")
    return _profile_from_dict(data)


def delete_profile(path: Path) -> None:
    if path.is_file():
        path.unlink()


def apply_profile(profile: ThemeProfile) -> list[str]:
    """Apply all settings from a ThemeProfile, verifying referenced themes/files exist."""
    notes: list[str] = []
    installed_themes = {t.name: t for t in scan_gtk_themes()}
    installed_icons, installed_cursors = scan_icon_and_cursor_themes()
    icon_names = {i.name for i in installed_icons}
    cursor_names = {c.name for c in installed_cursors}

    if profile.gtk_theme:
        if profile.gtk_theme in installed_themes:
            gsettings.set_gtk_theme(profile.gtk_theme)
            notes.append(f"GTK theme -> {profile.gtk_theme}")
        else:
            notes.append(f"GTK theme '{profile.gtk_theme}' not found (skipped)")

    if profile.shell_theme:
        if profile.shell_theme in installed_themes:
            try:
                gsettings.set_shell_theme(profile.shell_theme)
                notes.append(f"Shell theme -> {profile.shell_theme}")
            except Exception as exc:
                notes.append(f"Shell theme skipped ({exc})")
        else:
            notes.append(f"Shell theme '{profile.shell_theme}' not found (skipped)")
    else:
        try:
            gsettings.reset_setting(gsettings.USER_THEME_SCHEMA, "name")
        except Exception:
            pass

    if profile.gtk4_override_theme:
        t = installed_themes.get(profile.gtk4_override_theme)
        if t and t.has_gtk4:
            apply_gtk4_override(t.path)
            notes.append(f"GTK4/Libadwaita -> {profile.gtk4_override_theme}")
        else:
            notes.append(f"GTK4 theme '{profile.gtk4_override_theme}' not found (skipped)")
    else:
        clear_gtk4_override()

    if profile.icon_theme:
        if profile.icon_theme in icon_names:
            gsettings.set_icon_theme(profile.icon_theme)
            notes.append(f"Icons -> {profile.icon_theme}")
        else:
            notes.append(f"Icon theme '{profile.icon_theme}' not found (skipped)")

    if profile.cursor_theme:
        if profile.cursor_theme in cursor_names:
            gsettings.set_cursor_theme(profile.cursor_theme)
            notes.append(f"Cursors -> {profile.cursor_theme}")
        else:
            notes.append(f"Cursor theme '{profile.cursor_theme}' not found (skipped)")

    if profile.cursor_size > 0:
        gsettings.set_cursor_size(profile.cursor_size)

    if profile.color_scheme:
        gsettings.set_color_scheme(profile.color_scheme)

    if profile.accent_color:
        try:
            gsettings.set_accent_color(profile.accent_color)
        except Exception:
            pass

    if profile.interface_font:
        gsettings.set_interface_font(profile.interface_font)
    if profile.document_font:
        gsettings.set_document_font(profile.document_font)
    if profile.monospace_font:
        gsettings.set_monospace_font(profile.monospace_font)
    if profile.text_scaling > 0:
        gsettings.set_text_scaling(profile.text_scaling)

    if profile.wallpaper_uri:
        apply_wall = True
        parsed = urlparse(profile.wallpaper_uri)
        if parsed.scheme == "file":
            wall_path = Path(unquote(parsed.path))
            if not wall_path.exists():
                apply_wall = False
                notes.append(f"Wallpaper file missing: {wall_path.name} (skipped)")
        if apply_wall:
            try:
                gsettings.set_setting(gsettings.BACKGROUND_SCHEMA, "picture-uri", profile.wallpaper_uri)
                gsettings.set_setting(gsettings.BACKGROUND_SCHEMA, "picture-uri-dark", profile.wallpaper_uri)
            except Exception:
                pass

    return notes


def restore_user_default() -> list[str]:
    """Restore the auto-captured User Default profile."""
    prof = get_user_default_profile()
    if prof is None:
        raise FileNotFoundError("No 'User Default' profile has been saved yet.")
    return apply_profile(prof)


def reset_to_ubuntu_default() -> list[str]:
    """Reset desktop appearance to stock System Default (Ubuntu Yaru / GNOME defaults)."""
    notes: list[str] = []

    clear_gtk4_override()
    clear_default_cursor_inherits()
    notes.append("Cleared GTK4/Libadwaita override")

    # Reset interface keys first
    for key in (
        "gtk-theme",
        "icon-theme",
        "cursor-theme",
        "cursor-size",
        "color-scheme",
        "accent-color",
        "font-name",
        "document-font-name",
        "monospace-font-name",
        "text-scaling-factor",
    ):
        gsettings.reset_setting(gsettings.INTERFACE_SCHEMA, key)

    gsettings.reset_setting(gsettings.WM_SCHEMA, "theme")
    gsettings.reset_setting(gsettings.USER_THEME_SCHEMA, "name")
    gsettings.reset_setting(gsettings.BACKGROUND_SCHEMA, "picture-uri")
    gsettings.reset_setting(gsettings.BACKGROUND_SCHEMA, "picture-uri-dark")

    # Explicitly apply Ubuntu Yaru defaults if installed (in case upstream GNOME defaults differ)
    if Path("/usr/share/themes/Yaru").is_dir():
        gsettings.set_gtk_theme("Yaru")
        notes.append("GTK theme -> Yaru")
    if Path("/usr/share/icons/Yaru").is_dir():
        gsettings.set_icon_theme("Yaru")
        gsettings.set_cursor_theme("Yaru")
        notes.append("Icons & Cursors -> Yaru")
    try:
        gsettings.set_accent_color("orange")
    except Exception:
        pass
    gsettings.set_color_scheme("default")
    notes.append("Shell, Fonts, Accent Color & Wallpaper -> Ubuntu system default")

    return notes
