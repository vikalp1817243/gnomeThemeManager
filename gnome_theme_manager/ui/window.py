"""Main Libadwaita application window with collapsible sidebar icon rail."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from .. import APP_ID, APP_NAME, __version__
from ..core import app_config, previews, profiles
from .pages.dashboard import DashboardPage
from .pages.extensions import ExtensionsPage
from .pages.fonts import FontsPage
from .pages.icons_cursors import IconsCursorsPage
from .pages.profiles import ProfilesPage
from .pages.themes import ThemesPage
from .pages.wallpapers import WallpapersPage
from .theme import apply_app_theme

_NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("dashboard", "Overview", "gtm-overview-symbolic"),
    ("themes", "Themes", "gtm-themes-symbolic"),
    ("icons", "Icons & Cursors", "gtm-icons-symbolic"),
    ("fonts", "Fonts & Typography", "gtm-fonts-symbolic"),
    ("wallpapers", "Wallpapers", "gtm-wallpapers-symbolic"),
    ("extensions", "Extensions", "gtm-extensions-symbolic"),
    ("profiles", "Profiles", "gtm-profiles-symbolic"),
)


class MainWindow(Adw.ApplicationWindow):
    """Main GNOME Theme Manager window with collapsible sidebar rail."""

    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(1100, 740)
        self.set_size_request(520, 460)
        self.set_icon_name(APP_ID)
        self.add_css_class("gtm-window")

        # Fullscreen/maximized defaults to expanded sidebar; short/default window defaults to icon rail
        self._is_collapsed = True
        self._nav_buttons: dict[str, Gtk.Button] = {}
        self._nav_revealers: list[Gtk.Revealer] = []
        self._os_label = app_config.get_os_display_name()
        self._version_text = f"Version {__version__} • {self._os_label}"

        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        toolbar_view = Adw.ToolbarView()
        self.toast_overlay.set_child(toolbar_view)

        # Top unified HeaderBar
        header = Adw.HeaderBar()
        header.add_css_class("gtm-headerbar")
        toolbar_view.add_top_bar(header)

        toggle_btn = Gtk.Button.new_from_icon_name("gtm-menu-symbolic")
        toggle_btn.set_tooltip_text("Collapse / expand sidebar")
        toggle_btn.connect("clicked", lambda *_: self._toggle_sidebar())
        header.pack_start(toggle_btn)

        title_lbl = Gtk.Label(label=APP_NAME)
        title_lbl.add_css_class("gtm-window-title")
        header.set_title_widget(title_lbl)

        about_btn = Gtk.Button.new_from_icon_name("help-about-symbolic")
        about_btn.set_tooltip_text(f"About {APP_NAME}")
        about_btn.connect("clicked", lambda *_: self._show_about())
        header.pack_end(about_btn)

        refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Refresh installed themes & settings")
        refresh_btn.connect("clicked", lambda *_: self.refresh_all())
        header.pack_end(refresh_btn)

        # Root horizontal layout: Sidebar + Content ViewStack
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        toolbar_view.set_content(body)

        self.sidebar = self._build_sidebar()
        body.append(self.sidebar)

        self.stack = Adw.ViewStack()
        self.stack.set_hhomogeneous(False)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        body.append(self.stack)

        # Auto-capture the user's existing customized setup as 'User Default' on first launch
        _path, _prof, created_now = profiles.ensure_user_default_profile()

        # Build Overview immediately; defer heavy scans on hidden tabs until opened
        self.dashboard_page = DashboardPage(
            self.show_toast,
            self.refresh_all,
            lambda: self,
            on_navigate=self.navigate_to,
        )
        self.themes_page = ThemesPage(self.show_toast, self.refresh_all, defer_refresh=True)
        self.icons_page = IconsCursorsPage(self.show_toast, self.refresh_all, defer_refresh=True)
        self.fonts_page = FontsPage(
            self.show_toast,
            self.refresh_all,
            lambda: self,
            on_install_file=lambda p: self.dashboard_page.trigger_install_path(p),
            defer_refresh=True,
        )
        self.wallpapers_page = WallpapersPage(
            self.show_toast,
            self.refresh_all,
            lambda: self,
            on_install_file=lambda p: self.dashboard_page.trigger_install_path(p),
            defer_refresh=True,
        )
        self.extensions_page = ExtensionsPage(self.show_toast, self.refresh_all, defer_refresh=True)
        self.profiles_page = ProfilesPage(
            self.show_toast,
            self.refresh_all,
            lambda: self,
            on_theme_changed=self._on_app_theme_changed,
            defer_refresh=True,
        )

        self._pages = {
            "dashboard": self.dashboard_page,
            "themes": self.themes_page,
            "icons": self.icons_page,
            "fonts": self.fonts_page,
            "wallpapers": self.wallpapers_page,
            "extensions": self.extensions_page,
            "profiles": self.profiles_page,
        }
        self._dirty_pages: set[str] = {"themes", "icons", "fonts", "wallpapers", "extensions", "profiles"}

        for name, label, icon_name in _NAV_ITEMS:
            page = self.stack.add_titled_with_icon(self._pages[name], name, label, icon_name)
            page.set_needs_attention(False)

        self.stack.connect("notify::visible-child-name", self._on_tab_changed)
        self._set_active_nav("dashboard")
        self._apply_sidebar_state(True)

        # Keep sidebar open on maximized/fullscreen, icon-only on default/short window
        self.connect("notify::maximized", self._on_window_mode_changed)
        self.connect("notify::fullscreened", self._on_window_mode_changed)

        if created_now:
            self.show_toast("Saved your current customized setup as 'User Default' so you can revert anytime.")

    # ------------------------------------------------------------------
    # Sidebar Construction & Collapse State
    # ------------------------------------------------------------------

    def _build_sidebar(self) -> Gtk.Box:
        sb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        sb.add_css_class("gtm-sidebar")
        sb.set_vexpand(True)
        sb.set_hexpand(False)

        # Brand header (Stack cleanly switches expanded row vs centered icon rail)
        self._brand_stack = Gtk.Stack()
        self._brand_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._brand_stack.set_transition_duration(140)
        self._brand_stack.set_hhomogeneous(False)
        self._brand_stack.set_vhomogeneous(False)
        sb.append(self._brand_stack)

        # Expanded header: [AppIcon button] Theme Manager  (click icon to collapse/expand, no '+' button)
        exp_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        exp_hdr.set_margin_top(14)
        exp_hdr.set_margin_bottom(12)
        exp_hdr.set_margin_start(14)
        exp_hdr.set_margin_end(12)

        exp_icon_btn = self._make_brand_toggle_button()
        exp_hdr.append(exp_icon_btn)

        brand_lbl = Gtk.Label(label="Theme Manager")
        brand_lbl.set_xalign(0)
        brand_lbl.set_hexpand(True)
        brand_lbl.add_css_class("gtm-brand-title")
        exp_hdr.append(brand_lbl)
        self._brand_stack.add_named(exp_hdr, "expanded")

        # Collapsed header: centered clickable app icon (no '+' button)
        col_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        col_hdr.set_margin_top(14)
        col_hdr.set_margin_bottom(12)
        col_hdr.set_halign(Gtk.Align.CENTER)

        col_icon_btn = self._make_brand_toggle_button()
        col_icon_btn.set_halign(Gtk.Align.CENTER)
        col_hdr.append(col_icon_btn)
        self._brand_stack.add_named(col_hdr, "collapsed")

        # Nav items list
        nav_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        nav_box.set_margin_top(6)
        nav_box.set_margin_bottom(10)
        nav_box.set_margin_start(10)
        nav_box.set_margin_end(10)
        nav_box.set_vexpand(True)
        sb.append(nav_box)

        for name, label, icon_name in _NAV_ITEMS:
            btn = Gtk.Button()
            btn.set_has_frame(False)
            btn.add_css_class("gtm-nav-btn")
            btn.set_tooltip_text(label)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            row.set_valign(Gtk.Align.CENTER)

            indicator = Gtk.Box()
            indicator.add_css_class("gtm-nav-indicator")
            indicator.set_valign(Gtk.Align.CENTER)
            indicator.set_margin_end(8)
            row.append(indicator)

            icon = Gtk.Image.new_from_icon_name(icon_name)
            icon.set_pixel_size(18)
            icon.set_valign(Gtk.Align.CENTER)
            row.append(icon)

            rev = Gtk.Revealer()
            rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT)
            rev.set_transition_duration(170)
            rev.set_reveal_child(True)
            lbl = Gtk.Label(label=label)
            lbl.set_xalign(0)
            lbl.set_margin_start(10)
            lbl.set_single_line_mode(True)
            lbl.set_hexpand(True)
            rev.set_child(lbl)
            row.append(rev)
            self._nav_revealers.append(rev)

            btn.set_child(row)
            btn.connect("clicked", lambda _b, target=name: self.navigate_to(target))
            nav_box.append(btn)
            self._nav_buttons[name] = btn

        # Footer
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        footer.add_css_class("gtm-sidebar-footer")
        footer.set_margin_top(4)
        sb.append(footer)

        self._footer_stack = Gtk.Stack()
        self._footer_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._footer_stack.set_transition_duration(140)
        self._footer_stack.set_hexpand(True)
        self._footer_stack.set_hhomogeneous(False)
        self._footer_stack.set_vhomogeneous(False)
        footer.append(self._footer_stack)

        footer_exp = Gtk.Label(label=self._version_text)
        footer_exp.add_css_class("gtm-footer-label")
        footer_exp.set_xalign(0.5)
        footer_exp.set_single_line_mode(True)
        footer_exp.set_margin_top(12)
        footer_exp.set_margin_bottom(12)
        footer_exp.set_margin_start(10)
        footer_exp.set_margin_end(10)
        self._footer_stack.add_named(footer_exp, "expanded")

        footer_col = Gtk.Button.new_from_icon_name("help-about-symbolic")
        footer_col.set_has_frame(False)
        footer_col.set_tooltip_text(self._version_text)
        footer_col.set_halign(Gtk.Align.CENTER)
        footer_col.set_margin_top(10)
        footer_col.set_margin_bottom(10)
        footer_col.connect("clicked", lambda *_: self._show_about())
        self._footer_stack.add_named(footer_col, "collapsed")

        return sb

    def _make_brand_toggle_button(self) -> Gtk.Button:
        btn = Gtk.Button()
        btn.set_has_frame(False)
        btn.add_css_class("gtm-brand-btn")
        btn.set_tooltip_text(f"{APP_NAME} — Click to expand / collapse sidebar")
        btn.set_valign(Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name(APP_ID)
        icon.set_pixel_size(28)
        btn.set_child(icon)
        btn.connect("clicked", lambda *_: self._toggle_sidebar())
        return btn

    def _toggle_sidebar(self) -> None:
        self._apply_sidebar_state(not self._is_collapsed)

    def _on_window_mode_changed(self, _win, _pspec) -> None:
        is_large = self.is_maximized() or self.is_fullscreen()
        self._apply_sidebar_state(not is_large)

    def _apply_sidebar_state(self, collapsed: bool) -> None:
        self._is_collapsed = collapsed

        if collapsed:
            self.sidebar.add_css_class("collapsed")
            self._brand_stack.set_visible_child_name("collapsed")
            self._footer_stack.set_visible_child_name("collapsed")
        else:
            self.sidebar.remove_css_class("collapsed")
            self._brand_stack.set_visible_child_name("expanded")
            self._footer_stack.set_visible_child_name("expanded")

        for rev in self._nav_revealers:
            rev.set_reveal_child(not collapsed)
        for btn in self._nav_buttons.values():
            row = btn.get_child()
            if isinstance(row, Gtk.Box):
                row.set_halign(Gtk.Align.CENTER if collapsed else Gtk.Align.FILL)
                ind = row.get_first_child()
                if ind is not None:
                    ind.set_visible(not collapsed)

    # ------------------------------------------------------------------
    # Navigation & Refresh
    # ------------------------------------------------------------------

    def navigate_to(self, name: str) -> None:
        if name in self._pages:
            self.stack.set_visible_child_name(name)
            self._set_active_nav(name)

    def _set_active_nav(self, active_name: str) -> None:
        for name, btn in self._nav_buttons.items():
            if name == active_name:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

    def _on_tab_changed(self, stack: Adw.ViewStack, _pspec) -> None:
        name = stack.get_visible_child_name()
        if not name:
            return
        self._set_active_nav(name)
        if name in self._dirty_pages:
            self._dirty_pages.discard(name)
            page = self._pages.get(name)
            if page is not None:
                page.refresh()

    def _on_app_theme_changed(self, mode: str) -> None:
        chosen = apply_app_theme(mode, persist=True)
        self.show_toast(f"App appearance set to {chosen.title()}.")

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
        previews.clear_preview_caches()
        visible = self.stack.get_visible_child_name() or "dashboard"
        for name, page in self._pages.items():
            if name == visible or name == "dashboard":
                self._dirty_pages.discard(name)
                page.refresh()
            else:
                self._dirty_pages.add(name)
