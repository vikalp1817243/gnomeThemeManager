"""Fast in-process Gio.Settings wrapper (with gsettings CLI fallback) for theming, appearance, and Ubuntu Dock."""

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

try:
    import gi

    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    _HAS_GIO = True
except Exception:
    Gio = None  # type: ignore
    GLib = None  # type: ignore
    _HAS_GIO = False

_SETTINGS_CACHE: dict[str, Optional["Gio.Settings"]] = {}
_DEFAULT_SOURCE = Gio.SettingsSchemaSource.get_default() if _HAS_GIO else None


def is_gsettings_available() -> bool:
    return _HAS_GIO or shutil.which("gsettings") is not None


def _find_user_theme_schemadir() -> Optional[Path]:
    for d in _USER_THEME_SCHEMA_DIRS:
        if (d / "gschemas.compiled").is_file():
            return d
    return None


def _get_gio_settings(schema: str) -> Optional["Gio.Settings"]:
    if not _HAS_GIO:
        return None
    if schema in _SETTINGS_CACHE:
        return _SETTINGS_CACHE[schema]

    schema_obj = _DEFAULT_SOURCE.lookup(schema, True) if _DEFAULT_SOURCE else None
    if schema_obj is None and schema == USER_THEME_SCHEMA:
        sdir = _find_user_theme_schemadir()
        if sdir is not None:
            try:
                src = Gio.SettingsSchemaSource.new_from_directory(
                    str(sdir), _DEFAULT_SOURCE, False
                )
                schema_obj = src.lookup(schema, True)
            except Exception:
                schema_obj = None

    if schema_obj is None:
        _SETTINGS_CACHE[schema] = None
        return None

    settings_obj = Gio.Settings.new_full(schema_obj, None, None)
    _SETTINGS_CACHE[schema] = settings_obj
    return settings_obj


def _has_schema(schema: str) -> bool:
    return _get_gio_settings(schema) is not None


def _run_gsettings(args: list[str], schema_dir: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    cmd = ["gsettings"]
    if schema_dir is not None and schema_dir.is_dir():
        cmd.extend(["--schemadir", str(schema_dir)])
    cmd.extend(args)
    return subprocess.run(cmd, capture_output=True, text=True)


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == "'" and val[-1] == "'":
        return val[1:-1]
    return val


def get_setting(schema: str, key: str, default: str = "") -> str:
    gs = _get_gio_settings(schema)
    if gs is not None:
        try:
            schema_obj = gs.props.settings_schema
            if schema_obj and schema_obj.has_key(key):
                var = gs.get_value(key)
                t = var.get_type_string()
                if t == "s":
                    return var.get_string()
                if t == "b":
                    return "true" if var.get_boolean() else "false"
                if t in ("i", "u", "x", "t"):
                    return str(var.unpack())
                if t == "d":
                    return str(var.get_double())
                return str(var.unpack())
        except Exception:
            pass
        return default

    if not shutil.which("gsettings"):
        return default
    schema_dir = _find_user_theme_schemadir() if schema == USER_THEME_SCHEMA else None
    res = _run_gsettings(["get", schema, key], schema_dir=schema_dir)
    if res.returncode != 0:
        return default
    return _strip_quotes(res.stdout)


def set_setting(schema: str, key: str, value: str) -> None:
    gs = _get_gio_settings(schema)
    if gs is not None:
        schema_obj = gs.props.settings_schema
        if not schema_obj or not schema_obj.has_key(key):
            raise RuntimeError(f"Schema {schema} has no key {key}")
        key_obj = schema_obj.get_key(key)
        t = key_obj.get_value_type().dup_string()
        if t == "s":
            ok = gs.set_string(key, value)
        elif t == "b":
            ok = gs.set_boolean(key, value.strip().lower() == "true")
        elif t == "i":
            ok = gs.set_int(key, int(value))
        elif t == "u":
            ok = gs.set_uint(key, int(value))
        elif t == "d":
            ok = gs.set_double(key, float(value))
        else:
            ok = gs.set_value(key, GLib.Variant.parse(key_obj.get_value_type(), value, None, None))
        if not ok:
            raise RuntimeError(f"Failed to set {schema} {key}")
        Gio.Settings.sync()
        return

    if not shutil.which("gsettings"):
        raise RuntimeError("gsettings is not available on this system.")
    schema_dir = _find_user_theme_schemadir() if schema == USER_THEME_SCHEMA else None
    res = _run_gsettings(["set", schema, key, value], schema_dir=schema_dir)
    if res.returncode != 0:
        err = res.stderr.strip() or f"Failed to set {schema} {key}"
        raise RuntimeError(err)


def reset_setting(schema: str, key: str) -> None:
    gs = _get_gio_settings(schema)
    if gs is not None:
        try:
            schema_obj = gs.props.settings_schema
            if schema_obj and schema_obj.has_key(key):
                gs.reset(key)
                Gio.Settings.sync()
                return
        except Exception:
            pass
    if not shutil.which("gsettings"):
        return
    schema_dir = _find_user_theme_schemadir() if schema == USER_THEME_SCHEMA else None
    _run_gsettings(["reset", schema, key], schema_dir=schema_dir)


def get_int_setting(schema: str, key: str, default: int = 0) -> int:
    gs = _get_gio_settings(schema)
    if gs is not None:
        try:
            schema_obj = gs.props.settings_schema
            if schema_obj and schema_obj.has_key(key):
                return int(gs.get_int(key))
        except Exception:
            pass
    raw = get_setting(schema, key, str(default))
    try:
        return int(raw)
    except ValueError:
        return default


def get_bool_setting(schema: str, key: str, default: bool = False) -> bool:
    gs = _get_gio_settings(schema)
    if gs is not None:
        try:
            schema_obj = gs.props.settings_schema
            if schema_obj and schema_obj.has_key(key):
                return bool(gs.get_boolean(key))
        except Exception:
            pass
    raw = get_setting(schema, key, str(default).lower()).lower()
    if raw == "true":
        return True
    if raw == "false":
        return False
    return default


def get_float_setting(schema: str, key: str, default: float = 1.0) -> float:
    gs = _get_gio_settings(schema)
    if gs is not None:
        try:
            schema_obj = gs.props.settings_schema
            if schema_obj and schema_obj.has_key(key):
                return float(gs.get_double(key))
        except Exception:
            pass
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
    return _has_schema(USER_THEME_SCHEMA)


def get_icon_theme() -> str:
    return get_setting(INTERFACE_SCHEMA, "icon-theme")


def set_icon_theme(name: str) -> None:
    set_setting(INTERFACE_SCHEMA, "icon-theme", name)


def get_cursor_theme() -> str:
    return get_setting(INTERFACE_SCHEMA, "cursor-theme")


def set_cursor_theme(name: str) -> None:
    set_setting(INTERFACE_SCHEMA, "cursor-theme", name)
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
    return not get_bool_setting(DOCK_SCHEMA, "dock-fixed", True)


def set_dock_autohide(enabled: bool) -> None:
    set_setting(DOCK_SCHEMA, "dock-fixed", "false" if enabled else "true")
    set_setting(DOCK_SCHEMA, "autohide", "true" if enabled else "false")


def get_dock_transparency() -> str:
    return get_setting(DOCK_SCHEMA, "transparency-mode", "DEFAULT")


def set_dock_transparency(mode: str) -> None:
    set_setting(DOCK_SCHEMA, "transparency-mode", mode)
