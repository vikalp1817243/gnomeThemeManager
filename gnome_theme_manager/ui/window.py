"""Main Libadwaita application window."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from .. import APP_ID, APP_NAME, __version__
from ..core import profiles
from .pages.dashboard import DashboardPage
from .pages.extensions import ExtensionsPage
from .pages.fonts_walls import FontsWallpapersPage
from .pages.icons_cursors import IconsCursorsPage
from .pages.profiles import ProfilesPage
from .pages.themes import ThemesPage


class MainWindow(Adw.ApplicationWindow):
    """Main GNOME Theme Manager window."""

    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(980, 720)
        self.set_icon_name(APP_ID)

        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        toolbar_view = Adw.ToolbarView()
        self.toast_overlay.set_child(toolbar_view)

        header = Adw.HeaderBar()
        toolbar_view.add_top_bar(header)

        self.stack = Adw.ViewStack()
        toolbar_view.set_content(self.stack)

        switcher = Adw.ViewSwitcher()
        switcher.set_stack(self.stack)
        switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)

        window_title = Adw.WindowTitle(title=APP_NAME)

        about_btn = Gtk.Button.new_from_icon_name("help-about-symbolic")
        about_btn.set_tooltip_text(f"About {APP_NAME}")
        about_btn.connect("clicked", lambda *_: self._show_about())
        header.pack_end(about_btn)

        refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Refresh installed themes & settings")
        refresh_btn.connect("clicked", lambda *_: self.refresh_all())
        header.pack_end(refresh_btn)

        # Bottom switcher bar for narrow screens
        bottom_bar = Adw.ViewSwitcherBar()
        bottom_bar.set_stack(self.stack)
        toolbar_view.add_bottom_bar(bottom_bar)

        breakpoint_narrow = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse("max-width: 720sp")
        )
        breakpoint_narrow.add_setter(bottom_bar, "reveal", True)
        breakpoint_narrow.add_setter(header, "title-widget", window_title)
        self.add_breakpoint(breakpoint_narrow)

        # Auto-capture the user's existing customized setup as 'User Default' on first launch
        _path, _prof, created_now = profiles.ensure_user_default_profile()

        # Pages
        self.dashboard_page = DashboardPage(self.show_toast, self.refresh_all, lambda: self)
        self.themes_page = ThemesPage(self.show_toast, self.refresh_all)
        self.icons_page = IconsCursorsPage(self.show_toast, self.refresh_all)
        self.fonts_page = FontsWallpapersPage(self.show_toast, self.refresh_all)
        self.extensions_page = ExtensionsPage(self.show_toast, self.refresh_all)
        self.profiles_page = ProfilesPage(self.show_toast, self.refresh_all, lambda: self)

        self._add_page(self.dashboard_page, "dashboard", "Install", "folder-download-symbolic")
        self._add_page(self.themes_page, "themes", "Themes", "applications-graphics-symbolic")
        self._add_page(self.icons_page, "icons", "Icons & Cursors", "emblem-photos-symbolic")
        self._add_page(self.fonts_page, "fonts", "Fonts & Walls", "font-x-generic-symbolic")
        self._add_page(self.extensions_page, "extensions", "Extensions", "application-x-addon-symbolic")
        self._add_page(self.profiles_page, "profiles", "Profiles", "document-save-symbolic")

        if created_now:
            self.show_toast("Saved your current customized setup as 'User Default' so you can revert anytime.")

    def _add_page(self, widget: Gtk.Widget, name: str, title: str, icon_name: str) -> None:
        page = self.stack.add_titled_with_icon(widget, name, title, icon_name)
        page.set_needs_attention(False)

    def show_toast(self, message: str) -> None:
        toast = Adw.Toast.new(message)
        toast.set_timeout(4)
        self.toast_overlay.add_toast(toast)

    def _show_about(self) -> None:
        dialog = Adw.AboutDialog()
        dialog.set_application_name(APP_NAME)
        dialog.set_application_icon(APP_ID)
        dialog.set_version(__version__)
        dialog.set_comments(
            "All-in-one GUI and CLI for installing and managing Ubuntu and GNOME themes, "
            "icons, cursors, fonts, wallpapers, dock settings, and extensions."
        )
        dialog.present(self)

    def refresh_all(self) -> None:
        self.dashboard_page.refresh()
        self.themes_page.refresh()
        self.icons_page.refresh()
        self.fonts_page.refresh()
        self.extensions_page.refresh()
        self.profiles_page.refresh()
