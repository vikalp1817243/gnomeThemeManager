"""Adw.Application entry point for GNOME Theme Manager."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .. import APP_ID, APP_NAME
from .theme import apply_app_theme
from .window import MainWindow


class GnomeThemeManagerApp(Adw.Application):
    def __init__(self):
        GLib.set_prgname(APP_ID)
        GLib.set_application_name(APP_NAME)
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        display = Gdk.Display.get_default()
        if display is not None:
            icon_theme = Gtk.IconTheme.get_for_display(display)
            candidates = [
                # Repository / source checkout (dev mode)
                Path(__file__).resolve().parents[2] / "data" / "icons",
                # Custom prefix launcher (set by install.sh without overriding XDG_DATA_HOME)
                *(
                    [Path(os.environ["GTM_ICONS_DIR"])]
                    if os.environ.get("GTM_ICONS_DIR")
                    else []
                ),
                # Standard XDG user data dir
                Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "icons",
                # Prefix-installed data (pip / .deb / custom prefix)
                Path(sys.prefix) / "share" / "icons",
            ]
            for icon_dir in candidates:
                if icon_dir.is_dir():
                    icon_theme.add_search_path(str(icon_dir))
        # Apply saved UI theme (defaults to Obsidian on first launch)
        apply_app_theme()

    def do_activate(self) -> None:
        win = self.props.active_window
        if not win:
            win = MainWindow(self)
        win.present()


def launch_gui(argv: list[str] | None = None) -> int:
    app = GnomeThemeManagerApp()
    return app.run(argv if argv is not None else sys.argv)
