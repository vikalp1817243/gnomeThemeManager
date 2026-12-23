"""Install, uninstall, and system-wide enhancement utilities for GNOME Theme Manager."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from urllib.parse import unquote, urlparse

from .detector import AssetType, DetectedAsset, DetectionSession

USER_THEMES_DIR = Path.home() / ".local" / "share" / "themes"
LEGACY_THEMES_DIR = Path.home() / ".themes"
USER_ICONS_DIR = Path.home() / ".local" / "share" / "icons"
LEGACY_ICONS_DIR = Path.home() / ".icons"
USER_FONTS_DIR = Path.home() / ".local" / "share" / "fonts"
USER_BACKGROUNDS_DIR = Path.home() / ".local" / "share" / "backgrounds"
GTK4_CONFIG_DIR = Path.home() / ".config" / "gtk-4.0"

SYSTEM_THEMES_DIR = Path("/usr/share/themes")
SYSTEM_ICONS_DIR = Path("/usr/share/icons")
SYSTEM_FONTS_DIR = Path("/usr/local/share/fonts")


@dataclass
class InstallResult:
    asset_name: str
    asset_type: AssetType
    dest_path: Path
    success: bool
    message: str


def _validate_asset_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned or cleaned in (".", ".."):
        raise ValueError(f"Invalid asset name: {name!r}")
    if any(bad in cleaned for bad in ("/", "\\", "\x00")):
        raise ValueError(f"Unsafe characters in asset name: {name!r}")
    return cleaned


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _materialize_external_symlinks(root: Path) -> None:
    """Replace symlinks that escape `root` into the user's home with real copies so deletes won't break assets."""
    root_resolved = root.resolve()
    home_resolved = Path.home().resolve()
    for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
        current = Path(dirpath)
        for entry_name in list(dirnames) + list(filenames):
            entry = current / entry_name
            if not entry.is_symlink():
                continue
            try:
                target = entry.resolve()
            except OSError:
                continue
            if not target.exists():
                continue
            # Keep internal relative symlinks (common in cursor/icon themes) and system targets intact
            t_str = str(target)
            if t_str.startswith(str(root_resolved) + os.sep) or target == root_resolved:
                continue
            if not t_str.startswith(str(home_resolved) + os.sep):
                continue
            try:
                entry.unlink()
                if target.is_dir():
                    shutil.copytree(target, entry, symlinks=True)
                else:
                    shutil.copy2(target, entry)
            except OSError:
                continue


def _copy_tree_replace(src: Path, dst: Path) -> None:
    src_resolved = src.resolve()
    dst_resolved = dst.resolve()
    if src_resolved == dst_resolved:
        return
    if str(dst_resolved).startswith(str(src_resolved) + os.sep):
        raise ValueError(f"Destination '{dst}' cannot be inside source '{src}'.")
    if dst.exists() or dst.is_symlink():
        if dst.is_symlink() or dst.is_file():
            dst.unlink()
        else:
            shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)
    _materialize_external_symlinks(dst)


def _copy_file_safe(src: Path, dst: Path) -> Path:
    """Copy a file to `dst`, avoiding SameFileError when src and dst resolve identically."""
    if src.resolve() == dst.resolve():
        return dst
    _ensure_dir(dst.parent)
    shutil.copy2(src, dst)
    return dst


def persist_wallpaper_for_profile(wallpaper_uri: str) -> str:
    """Copy an external file:// wallpaper into ~/.local/share/backgrounds so snapshots survive deletions."""
    if not wallpaper_uri:
        return wallpaper_uri
    parsed = urlparse(wallpaper_uri)
    if parsed.scheme != "file":
        return wallpaper_uri
    src = Path(unquote(parsed.path))
    if not src.is_file():
        return wallpaper_uri
    src_resolved = src.resolve()
    safe_roots = [
        USER_BACKGROUNDS_DIR.resolve(),
        Path("/usr/share/backgrounds").resolve(),
        Path("/usr/local/share/backgrounds").resolve(),
    ]
    if any(str(src_resolved).startswith(str(root) + os.sep) for root in safe_roots):
        return wallpaper_uri

    _ensure_dir(USER_BACKGROUNDS_DIR)
    safe_filename = _validate_asset_name(src.name)
    dst = USER_BACKGROUNDS_DIR / safe_filename
    if dst.exists():
        # Avoid silently clobbering a different wallpaper with the same filename
        try:
            if dst.stat().st_size == src.stat().st_size and dst.read_bytes() == src.read_bytes():
                return dst.resolve().as_uri()
        except OSError:
            pass
        stem = dst.stem
        suffix = dst.suffix
        counter = 1
        while (USER_BACKGROUNDS_DIR / f"{stem}-{counter}{suffix}").exists():
            counter += 1
        dst = USER_BACKGROUNDS_DIR / f"{stem}-{counter}{suffix}"

    shutil.copy2(src_resolved, dst)
    return dst.resolve().as_uri()


def _run_pkexec_copy(src: Path, dst: Path) -> None:
    """Copy directory to a root-owned system path using pkexec."""
    script = (
        f"rm -rf {shlex.quote(str(dst))} && "
        f"mkdir -p {shlex.quote(str(dst.parent))} && "
        f"cp -a {shlex.quote(str(src))} {shlex.quote(str(dst))} && "
        f"chmod -R a+rX {shlex.quote(str(dst))}"
    )
    subprocess.run(["pkexec", "sh", "-c", script], check=True, capture_output=True, text=True)


def _update_icon_cache(icon_dir: Path) -> None:
    if shutil.which("gtk-update-icon-cache") and (icon_dir / "index.theme").is_file():
        subprocess.run(
            ["gtk-update-icon-cache", "-f", "-t", str(icon_dir)],
            capture_output=True,
            text=True,
        )


def _update_font_cache() -> None:
    if shutil.which("fc-cache"):
        subprocess.run(["fc-cache", "-f"], capture_output=True, text=True)


def install_detected_asset(
    asset: DetectedAsset,
    system_wide: bool = False,
) -> InstallResult:
    """Install a single DetectedAsset to the appropriate directory."""
    try:
        safe_name = _validate_asset_name(asset.name)

        if asset.asset_type == AssetType.GTK_THEME:
            base = SYSTEM_THEMES_DIR if system_wide else USER_THEMES_DIR
            dst = base / safe_name
            if system_wide:
                _run_pkexec_copy(asset.source_path, dst)
            else:
                _ensure_dir(base)
                _copy_tree_replace(asset.source_path, dst)
            return InstallResult(
                asset_name=safe_name,
                asset_type=asset.asset_type,
                dest_path=dst,
                success=True,
                message=f"Installed GTK/Shell theme '{safe_name}' to {dst}",
            )

        if asset.asset_type in (AssetType.ICON_THEME, AssetType.CURSOR_THEME):
            base = SYSTEM_ICONS_DIR if system_wide else USER_ICONS_DIR
            dst = base / safe_name
            if system_wide:
                _run_pkexec_copy(asset.source_path, dst)
                subprocess.run(
                    ["pkexec", "gtk-update-icon-cache", "-f", "-t", str(dst)],
                    capture_output=True,
                    text=True,
                )
            else:
                _ensure_dir(base)
                _copy_tree_replace(asset.source_path, dst)
                _update_icon_cache(dst)
            kind = "Icon theme" if asset.asset_type == AssetType.ICON_THEME else "Cursor theme"
            return InstallResult(
                asset_name=safe_name,
                asset_type=asset.asset_type,
                dest_path=dst,
                success=True,
                message=f"Installed {kind} '{safe_name}' to {dst}",
            )

        if asset.asset_type == AssetType.FONT:
            base = SYSTEM_FONTS_DIR if system_wide else USER_FONTS_DIR
            dst_dir = base / safe_name
            if system_wide:
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_dir = Path(tmp) / safe_name
                    tmp_dir.mkdir(parents=True, exist_ok=True)
                    for f in asset.extra_files:
                        shutil.copy2(f, tmp_dir / f.name)
                    _run_pkexec_copy(tmp_dir, dst_dir)
                    subprocess.run(["pkexec", "fc-cache", "-f"], capture_output=True, text=True)
            else:
                _ensure_dir(dst_dir)
                for f in asset.extra_files:
                    _copy_file_safe(f, dst_dir / f.name)
                _update_font_cache()
            return InstallResult(
                asset_name=safe_name,
                asset_type=asset.asset_type,
                dest_path=dst_dir,
                success=True,
                message=f"Installed {len(asset.extra_files)} font file(s) to {dst_dir}",
            )

        if asset.asset_type == AssetType.WALLPAPER:
            _ensure_dir(USER_BACKGROUNDS_DIR)
            safe_filename = _validate_asset_name(asset.source_path.name)
            dst = USER_BACKGROUNDS_DIR / safe_filename
            _copy_file_safe(asset.source_path, dst)
            return InstallResult(
                asset_name=safe_name,
                asset_type=asset.asset_type,
                dest_path=dst,
                success=True,
                message=f"Installed wallpaper '{safe_filename}' to {dst}",
            )

        return InstallResult(
            asset_name=safe_name,
            asset_type=asset.asset_type,
            dest_path=asset.source_path,
            success=False,
            message=f"Unsupported asset type: {asset.asset_type}",
        )
    except subprocess.CalledProcessError as exc:
        err = exc.stderr.strip() if exc.stderr else str(exc)
        return InstallResult(
            asset_name=asset.name,
            asset_type=asset.asset_type,
            dest_path=asset.source_path,
            success=False,
            message=f"Command failed: {err}",
        )
    except Exception as exc:
        return InstallResult(
            asset_name=asset.name,
            asset_type=asset.asset_type,
            dest_path=asset.source_path,
            success=False,
            message=str(exc),
        )


def install_from_path(input_path: Path, system_wide: bool = False) -> list[InstallResult]:
    """Detect and install all assets from a file, archive, or directory."""
    with DetectionSession(input_path) as session:
        if not session.assets:
            raise ValueError(
                "No supported themes, icons, cursors, fonts, or wallpapers were detected in the selected path."
            )
        return [install_detected_asset(asset, system_wide=system_wide) for asset in session.assets]


def uninstall_user_path(path: Path) -> None:
    """Safely remove a user-installed theme, icon, cursor, font, or wallpaper."""
    resolved = path.expanduser().resolve()
    allowed_roots = [
        USER_THEMES_DIR.resolve(),
        LEGACY_THEMES_DIR.resolve(),
        USER_ICONS_DIR.resolve(),
        LEGACY_ICONS_DIR.resolve(),
        USER_FONTS_DIR.resolve(),
        USER_BACKGROUNDS_DIR.resolve(),
    ]
    if not any(str(resolved).startswith(str(root) + os.sep) for root in allowed_roots):
        raise PermissionError(f"Refusing to delete non-user path: {resolved}")

    # Clean up active GTK4 override if deleting that theme so no dangling symlinks remain
    is_theme_dir = any(
        str(resolved).startswith(str(r) + os.sep)
        for r in (USER_THEMES_DIR.resolve(), LEGACY_THEMES_DIR.resolve())
    )
    if is_theme_dir and get_gtk4_override_theme() == resolved.name:
        clear_gtk4_override()

    # Clean up ~/.icons/default/index.theme if it points at a cursor theme being deleted
    is_icon_dir = any(
        str(resolved).startswith(str(r) + os.sep)
        for r in (USER_ICONS_DIR.resolve(), LEGACY_ICONS_DIR.resolve())
    )
    if is_icon_dir and _get_default_cursor_inherits() == resolved.name:
        clear_default_cursor_inherits()

    if resolved.is_symlink() or resolved.is_file():
        resolved.unlink()
    elif resolved.is_dir():
        shutil.rmtree(resolved)

    # Remove dangling legacy symlinks left pointing to the deleted path
    if is_theme_dir:
        _prune_dangling_symlinks(LEGACY_THEMES_DIR, resolved)
    elif is_icon_dir:
        _prune_dangling_symlinks(LEGACY_ICONS_DIR, resolved)

    if str(resolved).startswith(str(USER_FONTS_DIR.resolve())):
        _update_font_cache()


def _prune_dangling_symlinks(directory: Path, removed_target: Path) -> None:
    if not directory.is_dir():
        return
    for entry in directory.iterdir():
        if entry.is_symlink() and not entry.exists():
            try:
                raw_target = Path(os.readlink(entry))
                resolved_target = (
                    raw_target if raw_target.is_absolute() else (entry.parent / raw_target)
                ).resolve()
                if resolved_target == removed_target:
                    entry.unlink()
            except OSError:
                continue


# ---------------------------------------------------------------------------
# GTK4 / Libadwaita Override
# ---------------------------------------------------------------------------

_GTK4_MANAGED_ITEMS = ("gtk.css", "gtk-dark.css", "assets")


def apply_gtk4_override(theme_dir: Path) -> str:
    """Link a theme's gtk-4.0 files into ~/.config/gtk-4.0 so Libadwaita apps match."""
    gtk4_src = theme_dir / "gtk-4.0"
    if not gtk4_src.is_dir():
        raise FileNotFoundError(f"Theme '{theme_dir.name}' does not include a gtk-4.0 directory.")

    _ensure_dir(GTK4_CONFIG_DIR)
    linked: list[str] = []

    for item_name in _GTK4_MANAGED_ITEMS:
        target = GTK4_CONFIG_DIR / item_name
        src_item = gtk4_src / item_name

        if target.is_symlink():
            target.unlink()
        elif target.exists():
            backup = GTK4_CONFIG_DIR / f"{item_name}.gtm-backup"
            if not backup.exists():
                shutil.move(str(target), str(backup))
            else:
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()

        if src_item.exists():
            target.symlink_to(src_item)
            linked.append(item_name)

    if not linked:
        raise FileNotFoundError(f"No gtk.css, gtk-dark.css, or assets found in {gtk4_src}")

    return f"Linked {', '.join(linked)} from '{theme_dir.name}' to {GTK4_CONFIG_DIR}"


def clear_gtk4_override() -> str:
    """Remove GTK4/Libadwaita theme symlinks and restore backups if present."""
    if not GTK4_CONFIG_DIR.exists():
        return "No GTK4 override active."

    removed: list[str] = []
    for item_name in _GTK4_MANAGED_ITEMS:
        target = GTK4_CONFIG_DIR / item_name
        if target.is_symlink():
            target.unlink()
            removed.append(item_name)
        backup = GTK4_CONFIG_DIR / f"{item_name}.gtm-backup"
        if backup.exists() and not target.exists():
            shutil.move(str(backup), str(target))

    if removed:
        return f"Cleared GTK4 override ({', '.join(removed)})."
    return "No GTK4 override symlinks found."


def get_gtk4_override_theme() -> Optional[str]:
    """Return the theme name currently linked in ~/.config/gtk-4.0, or None."""
    gtk_css = GTK4_CONFIG_DIR / "gtk.css"
    if gtk_css.is_symlink():
        try:
            resolved = gtk_css.resolve()
            if resolved.parent.name == "gtk-4.0":
                return resolved.parent.parent.name
        except Exception:
            pass
    return None


# ---------------------------------------------------------------------------
# Ubuntu XWayland / Snap / Electron Cursor Fix & Legacy Symlink Sync
# ---------------------------------------------------------------------------

def set_default_cursor_inherits(cursor_name: str) -> Path:
    """Write ~/.icons/default/index.theme so XWayland, Snap, and Electron apps use the active cursor."""
    safe_cursor = _validate_asset_name(cursor_name)
    default_dir = LEGACY_ICONS_DIR / "default"
    _ensure_dir(default_dir)
    index_file = default_dir / "index.theme"
    index_file.write_text(
        f"# Managed by GNOME Theme Manager\n[Icon Theme]\nInherits={safe_cursor}\n",
        encoding="utf-8",
    )
    return index_file


def _get_default_cursor_inherits() -> Optional[str]:
    """Return the cursor theme name in a GTM-managed ~/.icons/default/index.theme, or None."""
    index_file = LEGACY_ICONS_DIR / "default" / "index.theme"
    if not index_file.is_file():
        return None
    try:
        text = index_file.read_text(encoding="utf-8", errors="replace")
        if "Managed by GNOME Theme Manager" not in text:
            return None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("Inherits="):
                return stripped.split("=", 1)[1].strip() or None
    except Exception:
        pass
    return None


def clear_default_cursor_inherits() -> None:
    """Remove ~/.icons/default/index.theme if managed by GNOME Theme Manager."""
    index_file = LEGACY_ICONS_DIR / "default" / "index.theme"
    if index_file.is_file():
        try:
            text = index_file.read_text(encoding="utf-8", errors="replace")
            if "Managed by GNOME Theme Manager" in text:
                index_file.unlink()
        except Exception:
            pass


def sync_legacy_symlinks() -> tuple[int, int]:
    """Symlink user themes/icons from ~/.local/share into ~/.themes and ~/.icons for legacy/Snap apps."""
    theme_links = 0
    icon_links = 0

    if USER_THEMES_DIR.is_dir():
        _ensure_dir(LEGACY_THEMES_DIR)
        for entry in USER_THEMES_DIR.iterdir():
            if entry.is_dir() and not entry.name.startswith("."):
                link = LEGACY_THEMES_DIR / entry.name
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(entry)
                    theme_links += 1

    if USER_ICONS_DIR.is_dir():
        _ensure_dir(LEGACY_ICONS_DIR)
        for entry in USER_ICONS_DIR.iterdir():
            if entry.is_dir() and not entry.name.startswith(".") and entry.name != "default":
                link = LEGACY_ICONS_DIR / entry.name
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(entry)
                    icon_links += 1

    return theme_links, icon_links


# ---------------------------------------------------------------------------
# Flatpak Theme Override
# ---------------------------------------------------------------------------

def is_flatpak_available() -> bool:
    return shutil.which("flatpak") is not None


def _parse_flatpak_theming_enabled(override_output: str) -> bool:
    """Parse `flatpak override --user --show` output and check theme/icon access."""
    granted: set[str] = set()
    denied: set[str] = set()
    in_context = False

    for raw_line in override_output.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_context = line == "[Context]"
            continue
        if in_context and line.startswith("filesystems="):
            value = line.split("=", 1)[1]
            for entry in value.split(";"):
                entry = entry.strip()
                if not entry:
                    continue
                is_negated = entry.startswith("!")
                cleaned = entry[1:] if is_negated else entry
                fs_path = cleaned.split(":", 1)[0]
                if is_negated:
                    denied.add(fs_path)
                    granted.discard(fs_path)
                else:
                    granted.add(fs_path)
                    denied.discard(fs_path)

    return (
        "xdg-data/themes" in granted
        and "xdg-data/icons" in granted
        and "xdg-data/themes" not in denied
        and "xdg-data/icons" not in denied
    )


def is_flatpak_theming_enabled() -> bool:
    if not is_flatpak_available():
        return False
    xdg_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    global_override = xdg_data / "flatpak" / "overrides" / "global"
    if not global_override.is_file():
        return False
    try:
        return _parse_flatpak_theming_enabled(global_override.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return False


def enable_flatpak_theming() -> str:
    if not is_flatpak_available():
        raise RuntimeError("Flatpak is not installed on this system.")
    subprocess.run(
        [
            "flatpak",
            "override",
            "--user",
            "--filesystem=xdg-data/themes:ro",
            "--filesystem=xdg-data/icons:ro",
            "--filesystem=~/.themes:ro",
            "--filesystem=~/.icons:ro",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return "Granted Flatpak apps read-only access to user themes and icons."


def disable_flatpak_theming() -> str:
    if not is_flatpak_available():
        raise RuntimeError("Flatpak is not installed on this system.")
    subprocess.run(
        [
            "flatpak",
            "override",
            "--user",
            "--nofilesystem=xdg-data/themes",
            "--nofilesystem=xdg-data/icons",
            "--nofilesystem=~/.themes",
            "--nofilesystem=~/.icons",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return "Revoked Flatpak user theme/icon filesystem overrides."
