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

        about_btn = Gtk.Button.new_from_icon_name("help-about-symbolic")
        about_btn.set_tooltip_text(f"About {APP_NAME}")
        about_btn.connect("clicked", lambda *_: self._show_about())
        header.pack_end(about_btn)

        refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Refresh installed themes & settings")
        refresh_btn.connect("clicked", lambda *_: self.refresh_all())
        header.pack_end(refresh_btn)

        bottom_bar = Adw.ViewSwitcherBar()
        bottom_bar.set_stack(self.stack)
        toolbar_view.add_bottom_bar(bottom_bar)

        # Auto-capture the user's existing customized setup as 'User Default' on first launch
        _path, _prof, created_now = profiles.ensure_user_default_profile()

        # Build Dashboard immediately; defer heavy scans on hidden tabs until opened
        self.dashboard_page = DashboardPage(self.show_toast, self.refresh_all, lambda: self)
        self.themes_page = ThemesPage(self.show_toast, self.refresh_all, defer_refresh=True)
        self.icons_page = IconsCursorsPage(self.show_toast, self.refresh_all, defer_refresh=True)
        self.fonts_page = FontsWallpapersPage(self.show_toast, self.refresh_all, defer_refresh=True)
        self.extensions_page = ExtensionsPage(self.show_toast, self.refresh_all, defer_refresh=True)
        self.profiles_page = ProfilesPage(self.show_toast, self.refresh_all, lambda: self, defer_refresh=True)

        self._pages = {
            "dashboard": self.dashboard_page,
            "themes": self.themes_page,
            "icons": self.icons_page,
            "fonts": self.fonts_page,
            "extensions": self.extensions_page,
            "profiles": self.profiles_page,
        }
        self._dirty_pages: set[str] = {"themes", "icons", "fonts", "extensions", "profiles"}

        self._add_page(self.dashboard_page, "dashboard", "Install", "folder-download-symbolic")
        self._add_page(self.themes_page, "themes", "Themes", "applications-graphics-symbolic")
        self._add_page(self.icons_page, "icons", "Icons & Cursors", "emblem-photos-symbolic")
        self._add_page(self.fonts_page, "fonts", "Fonts & Walls", "font-x-generic-symbolic")
        self._add_page(self.extensions_page, "extensions", "Extensions", "application-x-addon-symbolic")
        self._add_page(self.profiles_page, "profiles", "Profiles", "document-save-symbolic")

        self.stack.connect("notify::visible-child-name", self._on_tab_changed)

        if created_now:
            self.show_toast("Saved your current customized setup as 'User Default' so you can revert anytime.")

    def _add_page(self, widget: Gtk.Widget, name: str, title: str, icon_name: str) -> None:
        page = self.stack.add_titled_with_icon(widget, name, title, icon_name)
        page.set_needs_attention(False)

    def _on_tab_changed(self, stack: Adw.ViewStack, _pspec) -> None:
        name = stack.get_visible_child_name()
        if name and name in self._dirty_pages:
            self._dirty_pages.discard(name)
            page = self._pages.get(name)
            if page is not None:
                page.refresh()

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
        visible = self.stack.get_visible_child_name() or "dashboard"
        for name, page in self._pages.items():
            if name == visible or name == "dashboard":
                self._dirty_pages.discard(name)
                page.refresh()
            else:
                self._dirty_pages.add(name)
