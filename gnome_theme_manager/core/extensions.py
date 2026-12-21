"""GNOME Shell extensions discovery, toggling, and curated suggestions."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class SuggestedExtension:
    uuid: str
    name: str
    description: str
    category: str
    ego_url: str


@dataclass
class InstalledExtension:
    uuid: str
    name: str
    enabled: bool
    version: str = ""
    description: str = ""


CURATED_EXTENSIONS: list[SuggestedExtension] = [
    SuggestedExtension(
        uuid="user-theme@gnome-shell-extensions.gcampax.github.com",
        name="User Themes",
        description="Required to apply custom GNOME Shell themes (top bar, quick settings, overview) from your home directory.",
        category="Essential",
        ego_url="https://extensions.gnome.org/extension/19/user-themes/",
    ),
    SuggestedExtension(
        uuid="blur-my-shell@aunetx",
        name="Blur my Shell",
        description="Adds customizable blur effects to the GNOME Shell top panel, overview, app grid, and dash.",
        category="Visual Polish",
        ego_url="https://extensions.gnome.org/extension/3193/blur-my-shell/",
    ),
    SuggestedExtension(
        uuid="dash-to-dock@micxgx.gmail.com",
        name="Dash to Dock",
        description="Highly customizable dock with transparency, icon sizing, auto-hide, and multi-monitor support.",
        category="Layout & Dock",
        ego_url="https://extensions.gnome.org/extension/307/dash-to-dock/",
    ),
    SuggestedExtension(
        uuid="openbar@neuromorph",
        name="Open Bar",
        description="Customize top bar, menus, dock, and shell colors with dynamic wallpaper-based or manual theming.",
        category="Visual Polish",
        ego_url="https://extensions.gnome.org/extension/6580/open-bar/",
    ),
    SuggestedExtension(
        uuid="just-perfection-desktop@just-perfection",
        name="Just Perfection",
        description="Tweak GNOME Shell UI elements, panel size, padding, workspaces, and animation speed.",
        category="Layout & Dock",
        ego_url="https://extensions.gnome.org/extension/3843/just-perfection/",
    ),
    SuggestedExtension(
        uuid="rounded-window-corners@fxgn",
        name="Rounded Window Corners Reborn",
        description="Applies consistent rounded corners and subtle outlines to all GTK3, GTK4, and legacy windows.",
        category="Visual Polish",
        ego_url="https://extensions.gnome.org/extension/7048/rounded-window-corners-reborn/",
    ),
    SuggestedExtension(
        uuid="burn-my-windows@schneegans.github.com",
        name="Burn My Windows",
        description="Stylish, GPU-accelerated window open and close animations.",
        category="Effects",
        ego_url="https://extensions.gnome.org/extension/4679/burn-my-windows/",
    ),
    SuggestedExtension(
        uuid="compiz-alike-magic-lamp-effect@hermes83.github.com",
        name="Compiz Alike Magic Lamp Effect",
        description="Smooth genie/magic-lamp minimize and unminimize animation.",
        category="Effects",
        ego_url="https://extensions.gnome.org/extension/3740/compiz-alike-magic-lamp-effect/",
    ),
]


def is_gnome_extensions_available() -> bool:
    return shutil.which("gnome-extensions") is not None


def get_gnome_shell_version() -> str:
    if not shutil.which("gnome-shell"):
        return "46"
    res = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True)
    m = re.search(r"(\d+)(?:\.(\d+))?", res.stdout)
    if m:
        return m.group(1)
    return "46"


def _list_extensions_via_dbus() -> Optional[dict[str, InstalledExtension]]:
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync(
            "org.gnome.Shell",
            "/org/gnome/Shell",
            "org.gnome.Shell.Extensions",
            "ListExtensions",
            None,
            GLib.VariantType("(a{sa{sv}})"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
        )
        raw = res.unpack()[0]
        result: dict[str, InstalledExtension] = {}
        for uuid, info in raw.items():
            ver_raw = info.get("version", "")
            if isinstance(ver_raw, float) and ver_raw.is_integer():
                ver = str(int(ver_raw))
            elif ver_raw != "":
                ver = str(ver_raw)
            else:
                ver = ""
            enabled = bool(info.get("enabled", False)) or info.get("state") == 1.0
            result[uuid] = InstalledExtension(
                uuid=uuid,
                name=str(info.get("name") or uuid),
                enabled=enabled,
                version=ver,
                description=str(info.get("description") or ""),
            )
        return result
    except Exception:
        return None


def list_installed_extensions() -> dict[str, InstalledExtension]:
    """Return mapping of uuid -> InstalledExtension (fast D-Bus lookup with CLI fallback)."""
    dbus_res = _list_extensions_via_dbus()
    if dbus_res is not None:
        return dbus_res

    if not is_gnome_extensions_available():
        return {}

    res = subprocess.run(["gnome-extensions", "list"], capture_output=True, text=True)
    if res.returncode != 0:
        return {}

    uuids = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    result: dict[str, InstalledExtension] = {}

    for uuid in uuids:
        info = subprocess.run(["gnome-extensions", "info", uuid], capture_output=True, text=True)
        name = uuid
        enabled = False
        version = ""
        desc = ""
        for line in info.stdout.splitlines():
            if line.strip().startswith("Name:"):
                name = line.split(":", 1)[1].strip()
            elif line.strip().startswith("Enabled:"):
                enabled = line.split(":", 1)[1].strip().lower() == "yes"
            elif line.strip().startswith("State:"):
                if line.split(":", 1)[1].strip().upper() in ("ACTIVE", "ENABLED"):
                    enabled = True
            elif line.strip().startswith("Version:"):
                version = line.split(":", 1)[1].strip()
            elif line.strip().startswith("Description:"):
                desc = line.split(":", 1)[1].strip()
        result[uuid] = InstalledExtension(
            uuid=uuid,
            name=name,
            enabled=enabled,
            version=version,
            description=desc,
        )

    return result


def set_extension_enabled(uuid: str, enabled: bool) -> None:
    if not is_gnome_extensions_available():
        raise RuntimeError("gnome-extensions CLI is not available.")
    action = "enable" if enabled else "disable"
    res = subprocess.run(["gnome-extensions", action, uuid], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"Failed to {action} {uuid}")


def open_extension_prefs(uuid: str) -> None:
    """Launch the extension's preferences dialog asynchronously."""
    if not is_gnome_extensions_available():
        raise RuntimeError("gnome-extensions CLI is not available.")
    subprocess.Popen(["gnome-extensions", "prefs", uuid])


_MAX_EXT_ZIP_BYTES = 50 * 1024 * 1024


def install_extension_from_ego(uuid: str, shell_version: Optional[str] = None) -> str:
    """Download and install an extension from extensions.gnome.org by UUID."""
    if not is_gnome_extensions_available():
        raise RuntimeError("gnome-extensions CLI is not available.")

    ver = shell_version or get_gnome_shell_version()
    query = urllib.parse.urlencode({"uuid": uuid, "shell_version": ver})
    info_url = f"https://extensions.gnome.org/extension-info/?{query}"
    req = urllib.request.Request(info_url, headers={"User-Agent": "GNOME-Theme-Manager/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        if getattr(resp, "status", 200) != 200:
            raise RuntimeError(f"extensions.gnome.org returned HTTP {resp.status}")
        data = json.loads(resp.read(1024 * 1024).decode("utf-8"))

    download_path = data.get("download_url")
    if not isinstance(download_path, str) or not download_path.startswith("/") or download_path.startswith("//"):
        raise RuntimeError(
            f"No compatible build found on extensions.gnome.org for GNOME Shell {ver}."
        )

    zip_url = f"https://extensions.gnome.org{download_path}"
    with tempfile.TemporaryDirectory(prefix="gtm_ext_") as tmp:
        zip_file = Path(tmp) / f"{uuid}.zip"
        zip_req = urllib.request.Request(zip_url, headers={"User-Agent": "GNOME-Theme-Manager/1.0"})
        with urllib.request.urlopen(zip_req, timeout=30) as resp:
            if getattr(resp, "status", 200) != 200:
                raise RuntimeError(f"Download failed with HTTP {resp.status}")
            payload = resp.read(_MAX_EXT_ZIP_BYTES + 1)
            if len(payload) > _MAX_EXT_ZIP_BYTES:
                raise RuntimeError("Extension archive exceeds 50 MiB safety limit.")
            zip_file.write_bytes(payload)

        res = subprocess.run(
            ["gnome-extensions", "install", "--force", str(zip_file)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"Failed to install {uuid}")

    return f"Installed '{uuid}'. You may need to log out and back in (or restart GNOME Shell) to activate it."
