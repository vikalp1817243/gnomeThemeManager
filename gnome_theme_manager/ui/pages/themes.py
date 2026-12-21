"""GTK & GNOME Shell Themes browser page."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from ...core import gsettings, installer, scanner
from ..utils import esc


class ThemesPage(Gtk.ScrolledWindow):
    """Browse and apply GTK3, GTK4/Libadwaita, and GNOME Shell themes."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self._all_themes: list[scanner.InstalledTheme] = []
        self._user_rows: list[Gtk.Widget] = []
        self._sys_rows: list[Gtk.Widget] = []

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(860)
        clamp.set_margin_top(20)
        clamp.set_margin_bottom(32)
        clamp.set_margin_start(18)
        clamp.set_margin_end(18)
        self.set_child(clamp)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        clamp.set_child(root)

        # Currently Applied section
        active_group = Adw.PreferencesGroup()
        active_group.set_title("Currently Applied Themes")
        root.append(active_group)

        self.active_gtk_row = Adw.ActionRow(title="Classic App Windows (GTK3)")
        self.active_shell_row = Adw.ActionRow(title="Top Bar &amp; Dock (GNOME Shell)")
        self.active_gtk4_row = Adw.ActionRow(title="Modern Apps (GTK4 / Libadwaita)")
        active_group.add(self.active_gtk_row)
        active_group.add(self.active_shell_row)
        active_group.add(self.active_gtk4_row)

        # Search
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search installed themes...")
        self.search_entry.connect("search-changed", lambda *_: self._render_list())
        root.append(self.search_entry)

        # User-installed section
        self.user_group = Adw.PreferencesGroup()
        self.user_group.set_title("User-Installed Themes (~/.local/share/themes)")
        self.user_group.set_description("Themes you added through this app or placed in your home folder.")
        root.append(self.user_group)

        # System section
        self.sys_group = Adw.PreferencesGroup()
        self.sys_group.set_title("System / Built-in Themes (/usr/share/themes)")
        self.sys_group.set_description("Default Ubuntu and system-wide themes.")
        root.append(self.sys_group)

        if not defer_refresh:
            self.refresh()

    def refresh(self) -> None:
        self._all_themes = scanner.scan_gtk_themes()
        self._render_list()

    def _clear_group(self, group: Adw.PreferencesGroup, rows: list[Gtk.Widget]) -> None:
        for r in rows:
            group.remove(r)
        rows.clear()

    def _render_list(self) -> None:
        self._clear_group(self.user_group, self._user_rows)
        self._clear_group(self.sys_group, self._sys_rows)

        active_gtk = gsettings.get_gtk_theme()
        active_shell = gsettings.get_shell_theme()
        active_gtk4 = installer.get_gtk4_override_theme()

        self.active_gtk_row.set_subtitle(esc(active_gtk or "Not set"))
        self.active_shell_row.set_subtitle(esc(active_shell or "Default"))
        self.active_gtk4_row.set_subtitle(esc(active_gtk4 or "Default Libadwaita (none)"))

        query = self.search_entry.get_text().strip().lower()
        filtered = [t for t in self._all_themes if not query or query in t.name.lower()]

        user_themes = [t for t in filtered if t.is_user]
        sys_themes = [t for t in filtered if not t.is_user]

        if not user_themes:
            empty = Adw.ActionRow(title="No user-installed themes yet")
            empty.set_subtitle("Add a theme on the Install tab and it will appear here.")
            self.user_group.add(empty)
            self._user_rows.append(empty)
        else:
            for theme in user_themes:
                row = self._build_theme_row(theme, active_gtk, active_shell, active_gtk4)
                self.user_group.add(row)
                self._user_rows.append(row)

        if not sys_themes:
            empty = Adw.ActionRow(title="No matching system themes")
            self.sys_group.add(empty)
            self._sys_rows.append(empty)
        else:
            for theme in sys_themes:
                row = self._build_theme_row(theme, active_gtk, active_shell, active_gtk4)
                self.sys_group.add(row)
                self._sys_rows.append(row)

    def _build_theme_row(
        self,
        theme: scanner.InstalledTheme,
        active_gtk: str,
        active_shell: str,
        active_gtk4: str | None,
    ) -> Adw.ActionRow:
        row = Adw.ActionRow()
        row.set_title(esc(theme.name))

        parts = []
        if theme.has_gtk3:
            parts.append("Classic Apps (GTK3)")
        if theme.has_gtk4:
            parts.append("Modern Apps (GTK4)")
        if theme.has_shell:
            parts.append("Top Bar (Shell)")

        active_tags = []
        if theme.name == active_gtk:
            active_tags.append("Classic Apps")
        if theme.name == active_shell:
            active_tags.append("Top Bar")
        if theme.name == active_gtk4:
            active_tags.append("Modern Apps")

        subtitle = " • ".join(parts) if parts else "Theme"
        if active_tags:
            subtitle += f"  [Active: {', '.join(active_tags)}]"
        row.set_subtitle(esc(subtitle))

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_valign(Gtk.Align.CENTER)

        full_btn = Gtk.Button(label="Applied" if active_tags else "Apply")
        if not active_tags:
            full_btn.add_css_class("suggested-action")
        full_btn.set_tooltip_text("Apply this theme to all supported parts")
        full_btn.connect("clicked", lambda _b, t=theme: self._apply_full(t))
        btn_box.append(full_btn)

        menu_btn = Gtk.MenuButton()
        menu_btn.set_icon_name("view-more-symbolic")
        menu_btn.set_tooltip_text("More options (apply individually or uninstall)")
        popover = Gtk.Popover()
        pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pop_box.set_margin_top(6)
        pop_box.set_margin_bottom(6)
        pop_box.set_margin_start(6)
        pop_box.set_margin_end(6)

        if theme.has_gtk3 or not (theme.has_shell or theme.has_gtk4):
            b = Gtk.Button(label="Classic Apps (GTK3) Only")
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, t=theme, p=popover: (p.popdown(), self._apply_gtk(t)))
            pop_box.append(b)

        if theme.has_shell:
            b = Gtk.Button(label="Top Bar & Dock (Shell) Only")
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, t=theme, p=popover: (p.popdown(), self._apply_shell(t)))
            pop_box.append(b)

        if theme.has_gtk4:
            b = Gtk.Button(label="Modern Apps (GTK4/Libadwaita) Only")
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, t=theme, p=popover: (p.popdown(), self._apply_gtk4(t)))
            pop_box.append(b)

        if theme.is_user:
            b = Gtk.Button(label="Uninstall Theme")
            b.add_css_class("flat")
            b.add_css_class("destructive-action")
            b.connect("clicked", lambda _b, t=theme, p=popover: (p.popdown(), self._delete_theme(t)))
            pop_box.append(b)

        popover.set_child(pop_box)
        menu_btn.set_popover(popover)
        btn_box.append(menu_btn)

        row.add_suffix(btn_box)
        return row

    def _apply_gtk(self, theme: scanner.InstalledTheme) -> None:
        try:
            gsettings.set_gtk_theme(theme.name)
            self.on_toast(f"Classic Apps (GTK3) set to '{theme.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Failed: {exc}")

    def _apply_shell(self, theme: scanner.InstalledTheme) -> None:
        try:
            gsettings.set_shell_theme(theme.name)
            self.on_toast(f"Top Bar / Shell theme set to '{theme.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Top Bar theme error (enable User Themes extension first): {exc}")

    def _apply_gtk4(self, theme: scanner.InstalledTheme) -> None:
        try:
            msg = installer.apply_gtk4_override(theme.path)
            self.on_toast(msg)
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Modern Apps (GTK4) error: {exc}")

    def _apply_full(self, theme: scanner.InstalledTheme) -> None:
        notes: list[str] = []
        try:
            gsettings.set_gtk_theme(theme.name)
            notes.append("Classic Apps")
        except Exception as exc:
            notes.append(f"Classic Apps err: {exc}")

        if theme.has_gtk4:
            try:
                installer.apply_gtk4_override(theme.path)
                notes.append("Modern Apps (GTK4)")
            except Exception as exc:
                notes.append(f"Modern Apps err: {exc}")

        if theme.has_shell:
            try:
                gsettings.set_shell_theme(theme.name)
                notes.append("Top Bar (Shell)")
            except Exception:
                notes.append("Top Bar skipped (enable User Themes)")

        self.on_toast(f"Applied '{theme.name}': {', '.join(notes)}")
        self.on_refresh_all()

    def _delete_theme(self, theme: scanner.InstalledTheme) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading(f"Uninstall '{theme.name}'?")
        dialog.set_body(
            f"This permanently removes {theme.path}.\n"
            "Any active GTK4 override pointing to this theme will be cleared."
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Uninstall")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._confirm_delete_theme(r, theme))
        dialog.present(self.get_root())

    def _confirm_delete_theme(self, response: str, theme: scanner.InstalledTheme) -> None:
        if response != "delete":
            return
        try:
            installer.uninstall_user_path(theme.path)
            self.on_toast(f"Uninstalled theme '{theme.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Delete failed: {exc}")
