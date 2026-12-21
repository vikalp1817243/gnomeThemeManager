"""Safe wrapper around GNOME gsettings for theming, appearance, and Ubuntu Dock."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Optional

from . import installer

INTERFACE_SCHEMA = "org.gnome.desktop.interface"
WM_SCHEMA = "org.gnome.desktop.wm.preferences"
BACKGROUND_SCHEMA = "org.gnome.desktop.background"
USER_THEME_SCHEMA = "org.gnome.shell.extensions.user-theme"
DOCK_SCHEMA = "org.gnome.shell.extensions.dash-to-dock"

_USER_THEME_SCHEMA_DIRS = [
    Path.home() / ".local/share/gnome-shell/extensions/user-theme@gnome-shell-extensions.gcampax.github.com/schemas",
    Path("/usr/share/gnome-shell/extensions/user-theme@gnome-shell-extensions.gcampax.github.com/schemas"),
]


def is_gsettings_available() -> bool:
    return shutil.which("gsettings") is not None


def _run_gsettings(args: list[str], schema_dir: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    cmd = ["gsettings"]
    if schema_dir is not None and schema_dir.is_dir():
        cmd.extend(["--schemadir", str(schema_dir)])
    cmd.extend(args)
    return subprocess.run(cmd, capture_output=True, text=True)


def _find_user_theme_schemadir() -> Optional[Path]:
    res = _run_gsettings(["list-schemas"])
    if res.returncode == 0 and USER_THEME_SCHEMA in res.stdout.splitlines():
        return None
    for d in _USER_THEME_SCHEMA_DIRS:
        if (d / "gschemas.compiled").is_file():
            return d
    return None


def _has_schema(schema: str) -> bool:
    if not is_gsettings_available():
        return False
    res = _run_gsettings(["list-schemas"])
    return res.returncode == 0 and schema in res.stdout.splitlines()


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == "'" and val[-1] == "'":
        return val[1:-1]
    return val


def get_setting(schema: str, key: str, default: str = "") -> str:
    if not is_gsettings_available():
        return default
    schema_dir = _find_user_theme_schemadir() if schema == USER_THEME_SCHEMA else None
    res = _run_gsettings(["get", schema, key], schema_dir=schema_dir)
    if res.returncode != 0:
        return default
    return _strip_quotes(res.stdout)


def set_setting(schema: str, key: str, value: str) -> None:
    if not is_gsettings_available():
        raise RuntimeError("gsettings is not available on this system.")
    schema_dir = _find_user_theme_schemadir() if schema == USER_THEME_SCHEMA else None
    res = _run_gsettings(["set", schema, key, value], schema_dir=schema_dir)
    if res.returncode != 0:
        err = res.stderr.strip() or f"Failed to set {schema} {key}"
        raise RuntimeError(err)


def reset_setting(schema: str, key: str) -> None:
    if not is_gsettings_available():
        return
    schema_dir = _find_user_theme_schemadir() if schema == USER_THEME_SCHEMA else None
    _run_gsettings(["reset", schema, key], schema_dir=schema_dir)


def get_int_setting(schema: str, key: str, default: int = 0) -> int:
    raw = get_setting(schema, key, str(default))
    try:
        return int(raw)
    except ValueError:
        return default


def get_bool_setting(schema: str, key: str, default: bool = False) -> bool:
    raw = get_setting(schema, key, str(default).lower()).lower()
    if raw == "true":
        return True
    if raw == "false":
        return False
    return default


def get_float_setting(schema: str, key: str, default: float = 1.0) -> float:
    raw = get_setting(schema, key, str(default))
    try:
        return float(raw)
    except ValueError:
        return default


# High-level getters & setters

def get_gtk_theme() -> str:
    return get_setting(INTERFACE_SCHEMA, "gtk-theme")


def set_gtk_theme(name: str) -> None:
    set_setting(INTERFACE_SCHEMA, "gtk-theme", name)
    try:
        set_setting(WM_SCHEMA, "theme", name)
    except Exception:
        pass


def get_shell_theme() -> str:
    return get_setting(USER_THEME_SCHEMA, "name")


def set_shell_theme(name: str) -> None:
    set_setting(USER_THEME_SCHEMA, "name", name)


def is_user_theme_schema_available() -> bool:
    if not is_gsettings_available():
        return False
    if _has_schema(USER_THEME_SCHEMA):
        return True
    return _find_user_theme_schemadir() is not None


def get_icon_theme() -> str:
    return get_setting(INTERFACE_SCHEMA, "icon-theme")


def set_icon_theme(name: str) -> None:
    set_setting(INTERFACE_SCHEMA, "icon-theme", name)


def get_cursor_theme() -> str:
    return get_setting(INTERFACE_SCHEMA, "cursor-theme")


def set_cursor_theme(name: str) -> None:
    set_setting(INTERFACE_SCHEMA, "cursor-theme", name)
    # Also update ~/.icons/default/index.theme so XWayland, Snap, and Electron apps match
    try:
        installer.set_default_cursor_inherits(name)
    except Exception:
        pass


def get_cursor_size() -> int:
    return get_int_setting(INTERFACE_SCHEMA, "cursor-size", 24)


def set_cursor_size(size: int) -> None:
    set_setting(INTERFACE_SCHEMA, "cursor-size", str(int(size)))


def get_color_scheme() -> str:
    return get_setting(INTERFACE_SCHEMA, "color-scheme", "default")


def set_color_scheme(scheme: str) -> None:
    set_setting(INTERFACE_SCHEMA, "color-scheme", scheme)


def get_accent_color() -> str:
    return get_setting(INTERFACE_SCHEMA, "accent-color", "blue")


def set_accent_color(color: str) -> None:
    set_setting(INTERFACE_SCHEMA, "accent-color", color)


def get_interface_font() -> str:
    return get_setting(INTERFACE_SCHEMA, "font-name")


def set_interface_font(font: str) -> None:
    set_setting(INTERFACE_SCHEMA, "font-name", font)


def get_document_font() -> str:
    return get_setting(INTERFACE_SCHEMA, "document-font-name")


def set_document_font(font: str) -> None:
    set_setting(INTERFACE_SCHEMA, "document-font-name", font)


def get_monospace_font() -> str:
    return get_setting(INTERFACE_SCHEMA, "monospace-font-name")


def set_monospace_font(font: str) -> None:
    set_setting(INTERFACE_SCHEMA, "monospace-font-name", font)


def get_text_scaling() -> float:
    return get_float_setting(INTERFACE_SCHEMA, "text-scaling-factor", 1.0)


def set_text_scaling(factor: float) -> None:
    set_setting(INTERFACE_SCHEMA, "text-scaling-factor", f"{factor:.2f}")


def get_wallpaper(dark: bool = False) -> str:
    key = "picture-uri-dark" if dark else "picture-uri"
    return get_setting(BACKGROUND_SCHEMA, key)


def set_wallpaper(image_path: Path, both: bool = True) -> None:
    uri = image_path.expanduser().resolve().as_uri()
    set_setting(BACKGROUND_SCHEMA, "picture-uri", uri)
    if both:
        set_setting(BACKGROUND_SCHEMA, "picture-uri-dark", uri)


# ---------------------------------------------------------------------------
# Ubuntu Dock (dash-to-dock) helpers
# ---------------------------------------------------------------------------

def is_ubuntu_dock_available() -> bool:
    return _has_schema(DOCK_SCHEMA)


def get_dock_position() -> str:
    return get_setting(DOCK_SCHEMA, "dock-position", "LEFT")


def set_dock_position(pos: str) -> None:
    set_setting(DOCK_SCHEMA, "dock-position", pos)


def get_dock_panel_mode() -> bool:
    return get_bool_setting(DOCK_SCHEMA, "extend-height", True)


def set_dock_panel_mode(extend: bool) -> None:
    set_setting(DOCK_SCHEMA, "extend-height", "true" if extend else "false")


def get_dock_icon_size() -> int:
    return get_int_setting(DOCK_SCHEMA, "dash-max-icon-size", 40)


def set_dock_icon_size(size: int) -> None:
    set_setting(DOCK_SCHEMA, "dash-max-icon-size", str(int(size)))


def get_dock_autohide() -> bool:
    # dock-fixed=false means intellihide/autohide is enabled
    return not get_bool_setting(DOCK_SCHEMA, "dock-fixed", True)


def set_dock_autohide(enabled: bool) -> None:
    set_setting(DOCK_SCHEMA, "dock-fixed", "false" if enabled else "true")
    set_setting(DOCK_SCHEMA, "autohide", "true" if enabled else "false")


def get_dock_transparency() -> str:
    return get_setting(DOCK_SCHEMA, "transparency-mode", "DEFAULT")


def set_dock_transparency(mode: str) -> None:
    set_setting(DOCK_SCHEMA, "transparency-mode", mode)
