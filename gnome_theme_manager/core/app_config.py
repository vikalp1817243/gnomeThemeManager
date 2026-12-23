"""Persistent application settings and OS metadata helpers."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "gnome-theme-manager"
SETTINGS_FILE = CONFIG_DIR / "settings.json"

VALID_UI_THEMES = ("obsidian", "dark", "light", "system")
DEFAULT_UI_THEME = "obsidian"


@dataclass
class AppSettings:
    ui_theme: str = DEFAULT_UI_THEME
    sidebar_collapsed: bool = False


_SETTINGS_FIELDS = {f.name for f in fields(AppSettings)}


def load_app_settings() -> AppSettings:
    """Load persisted UI settings, falling back to Obsidian default."""
    if not SETTINGS_FILE.is_file():
        return AppSettings()
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return AppSettings()
        filtered = {k: v for k, v in data.items() if k in _SETTINGS_FIELDS}
        theme = str(filtered.get("ui_theme", DEFAULT_UI_THEME)).lower()
        filtered["ui_theme"] = theme if theme in VALID_UI_THEMES else DEFAULT_UI_THEME
        filtered["sidebar_collapsed"] = bool(filtered.get("sidebar_collapsed", False))
        return AppSettings(**filtered)
    except Exception:
        return AppSettings()


def save_app_settings(settings: AppSettings) -> None:
    """Persist UI settings atomically."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    theme = settings.ui_theme.lower() if settings.ui_theme else DEFAULT_UI_THEME
    if theme not in VALID_UI_THEMES:
        theme = DEFAULT_UI_THEME
    clean = AppSettings(ui_theme=theme, sidebar_collapsed=bool(settings.sidebar_collapsed))
    tmp = SETTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(asdict(clean), indent=2), encoding="utf-8")
    tmp.replace(SETTINGS_FILE)


def get_ui_theme() -> str:
    return load_app_settings().ui_theme


def set_ui_theme(theme: str) -> str:
    normalized = theme.strip().lower()
    if normalized not in VALID_UI_THEMES:
        raise ValueError(f"Unsupported UI theme: {theme!r}")
    s = load_app_settings()
    s.ui_theme = normalized
    save_app_settings(s)
    return normalized


def get_sidebar_collapsed() -> bool:
    return load_app_settings().sidebar_collapsed


def set_sidebar_collapsed(collapsed: bool) -> None:
    s = load_app_settings()
    s.sidebar_collapsed = bool(collapsed)
    save_app_settings(s)


def get_os_display_name() -> str:
    """Return a concise OS name such as 'Ubuntu 26.04' from /etc/os-release."""
    os_release = Path("/etc/os-release")
    if not os_release.is_file():
        return "Linux"
    try:
        vals: dict[str, str] = {}
        for raw in os_release.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip().strip('"').strip("'")
        name = vals.get("NAME", "")
        ver_id = vals.get("VERSION_ID", "")
        if name and ver_id:
            return f"{name} {ver_id}"
        return vals.get("PRETTY_NAME") or name or "Linux"
    except Exception:
        return "Linux"
