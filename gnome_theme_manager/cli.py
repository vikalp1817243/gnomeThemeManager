"""One-command CLI for GNOME Theme Manager."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import APP_NAME, __version__
from .core import extensions, gsettings, installer, profiles, scanner
from .core.detector import AssetType, DetectionSession


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gnome-theme-manager",
        description=f"{APP_NAME} {__version__} — GUI & one-command CLI for Ubuntu themes, icons, cursors, fonts, and extensions.",
    )
    parser.add_argument("-v", "--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = parser.add_subparsers(dest="command")

    # install
    p_inst = sub.add_parser("install", help="Install a theme/icon/cursor/font/wallpaper archive, file, or folder")
    p_inst.add_argument("path", type=Path, help="Path to archive, folder, font, or image")
    p_inst.add_argument("--system", action="store_true", help="Install system-wide to /usr/share (uses pkexec)")
    p_inst.add_argument("--no-apply", action="store_true", help="Install only without activating")

    # apply
    p_apply = sub.add_parser("apply", help="Apply themes, icons, cursors, or color scheme in one command")
    p_apply.add_argument("--gtk", help="GTK theme name")
    p_apply.add_argument("--shell", help="GNOME Shell theme name")
    p_apply.add_argument("--gtk4", help="Link theme's gtk-4.0 to ~/.config/gtk-4.0 (Libadwaita)")
    p_apply.add_argument("--icons", help="Icon theme name")
    p_apply.add_argument("--cursor", help="Cursor theme name")
    p_apply.add_argument("--cursor-size", type=int, help="Cursor size in pixels")
    p_apply.add_argument("--scheme", choices=["default", "prefer-dark", "prefer-light"], help="Color scheme")
    p_apply.add_argument("--wallpaper", type=Path, help="Wallpaper image path")

    # status
    sub.add_parser("status", help="Show active themes, Libadwaita override, Flatpak, and User Themes status")

    # list
    p_list = sub.add_parser("list", help="List installed assets")
    p_list.add_argument("kind", choices=["themes", "icons", "cursors", "extensions", "profiles"])

    # profile
    p_prof = sub.add_parser("profile", help="Save or apply a full desktop theme profile")
    p_prof.add_argument("action", choices=["save", "apply"])
    p_prof.add_argument("name", help="Profile name")

    # reset-user
    p_ru = sub.add_parser("reset-user", help="Restore (or initialize/update) your saved User Default setup")
    p_ru.add_argument("--init", action="store_true", help="Auto-capture existing setup if User Default does not exist")
    p_ru.add_argument("--update", action="store_true", help="Overwrite User Default with current desktop setup")

    # reset-ubuntu
    sub.add_parser("reset-ubuntu", help="Reset desktop appearance to stock Ubuntu System Default (Yaru)")

    # sync-legacy
    sub.add_parser("sync-legacy", help="Symlink user themes/icons into ~/.themes and ~/.icons for legacy/Snap apps")

    # flatpak-fix
    p_fp = sub.add_parser("flatpak-fix", help="Grant or revoke Flatpak access to user themes/icons")
    p_fp.add_argument("--disable", action="store_true", help="Revoke Flatpak override")

    return parser


def run_cli(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "install":
        with DetectionSession(args.path) as session:
            if not session.assets:
                print("No supported themes, icons, cursors, fonts, or wallpapers found.", file=sys.stderr)
                return 1
            for asset in session.assets:
                res = installer.install_detected_asset(asset, system_wide=args.system)
                print(res.message)
                if res.success and not args.no_apply:
                    if asset.asset_type == AssetType.GTK_THEME:
                        gsettings.set_gtk_theme(asset.name)
                        if asset.has_gtk4:
                            print(installer.apply_gtk4_override(res.dest_path))
                        if asset.has_shell and gsettings.is_user_theme_schema_available():
                            gsettings.set_shell_theme(asset.name)
                    elif asset.asset_type == AssetType.ICON_THEME:
                        gsettings.set_icon_theme(asset.name)
                    elif asset.asset_type == AssetType.CURSOR_THEME:
                        gsettings.set_cursor_theme(asset.name)
                    elif asset.asset_type == AssetType.WALLPAPER:
                        gsettings.set_wallpaper(res.dest_path, both=True)
        return 0

    if args.command == "apply":
        if args.gtk:
            gsettings.set_gtk_theme(args.gtk)
            print(f"GTK theme -> {args.gtk}")
        if args.shell:
            gsettings.set_shell_theme(args.shell)
            print(f"Shell theme -> {args.shell}")
        if args.gtk4:
            themes = {t.name: t for t in scanner.scan_gtk_themes()}
            if args.gtk4 not in themes:
                print(f"Theme '{args.gtk4}' not found.", file=sys.stderr)
                return 1
            print(installer.apply_gtk4_override(themes[args.gtk4].path))
        if args.icons:
            gsettings.set_icon_theme(args.icons)
            print(f"Icon theme -> {args.icons}")
        if args.cursor:
            gsettings.set_cursor_theme(args.cursor)
            print(f"Cursor theme -> {args.cursor}")
        if args.cursor_size:
            gsettings.set_cursor_size(args.cursor_size)
            print(f"Cursor size -> {args.cursor_size}px")
        if args.scheme:
            gsettings.set_color_scheme(args.scheme)
            print(f"Color scheme -> {args.scheme}")
        if args.wallpaper:
            gsettings.set_wallpaper(args.wallpaper, both=True)
            print(f"Wallpaper -> {args.wallpaper}")
        return 0

    if args.command == "status":
        ud = profiles.get_user_default_profile()
        print(f"GTK Theme:       {gsettings.get_gtk_theme()}")
        print(f"Shell Theme:     {gsettings.get_shell_theme() or '(default)'}")
        print(f"GTK4/Libadwaita: {installer.get_gtk4_override_theme() or '(none)'}")
        print(f"Icon Theme:      {gsettings.get_icon_theme()}")
        print(f"Cursor Theme:    {gsettings.get_cursor_theme()} ({gsettings.get_cursor_size()}px)")
        print(f"Color Scheme:    {gsettings.get_color_scheme()}")
        print(f"Accent Color:    {gsettings.get_accent_color()}")
        print(f"Flatpak Access:  {'enabled' if installer.is_flatpak_theming_enabled() else 'disabled'}")
        print(f"User Default:    {'saved (' + ud.gtk_theme + ')' if ud else 'not saved'}")
        if gsettings.is_ubuntu_dock_available():
            print(f"Ubuntu Dock:     {gsettings.get_dock_position()} ({gsettings.get_dock_icon_size()}px)")
        return 0

    if args.command == "list":
        if args.kind == "themes":
            for t in scanner.scan_gtk_themes():
                scope = "user" if t.is_user else "system"
                print(f"{t.name} [{scope}]")
        elif args.kind == "icons":
            icons, _ = scanner.scan_icon_and_cursor_themes()
            for i in icons:
                scope = "user" if i.is_user else "system"
                print(f"{i.name} ({i.display_name}) [{scope}]")
        elif args.kind == "cursors":
            _, cursors = scanner.scan_icon_and_cursor_themes()
            for c in cursors:
                scope = "user" if c.is_user else "system"
                print(f"{c.name} ({c.display_name}) [{scope}]")
        elif args.kind == "extensions":
            for ext in extensions.list_installed_extensions().values():
                state = "enabled" if ext.enabled else "disabled"
                print(f"{ext.uuid} [{state}] - {ext.name}")
        elif args.kind == "profiles":
            for p, prof in profiles.list_profiles():
                print(f"{prof.name} ({p.name})")
        return 0

    if args.command == "profile":
        if args.action == "save":
            prof = profiles.capture_current_profile(args.name)
            path = profiles.save_profile(prof)
            print(f"Saved profile '{prof.name}' to {path}")
            return 0
        if args.action == "apply":
            for _p, prof in profiles.list_profiles():
                if prof.name.lower() == args.name.lower():
                    for note in profiles.apply_profile(prof):
                        print(note)
                    return 0
            print(f"Profile '{args.name}' not found.", file=sys.stderr)
            return 1

    if args.command == "reset-user":
        if args.init:
            path, prof, created = profiles.ensure_user_default_profile(force=False)
            status = "Captured" if created else "Already exists"
            print(f"{status}: User Default ({prof.gtk_theme}, {prof.icon_theme}) at {path}")
            return 0
        if args.update:
            path, prof, _ = profiles.ensure_user_default_profile(force=True)
            print(f"Updated User Default ({prof.gtk_theme}, {prof.icon_theme}) at {path}")
            return 0
        for note in profiles.restore_user_default():
            print(note)
        return 0

    if args.command == "reset-ubuntu":
        for note in profiles.reset_to_ubuntu_default():
            print(note)
        return 0

    if args.command == "sync-legacy":
        t_cnt, i_cnt = installer.sync_legacy_symlinks()
        print(f"Synced {t_cnt} theme link(s) and {i_cnt} icon link(s) to ~/.themes and ~/.icons.")
        return 0

    if args.command == "flatpak-fix":
        if args.disable:
            print(installer.disable_flatpak_theming())
        else:
            print(installer.enable_flatpak_theming())
        return 0

    parser.print_help()
    return 1
