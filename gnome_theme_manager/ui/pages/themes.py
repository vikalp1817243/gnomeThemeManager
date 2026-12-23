"""GTK & GNOME Shell Themes browser page with filter pills and swatch cards."""

from __future__ import annotations

import threading
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk

from ...core import gsettings, installer, previews, scanner
from ..utils import esc
from ..widgets import (
    make_badge,
    make_empty_card,
    make_filter_pills,
    make_page_header,
    make_search_entry,
    make_section_header,
    make_theme_swatch,
)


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
        self._palettes: dict[str, previews.ThemePalette] = {}
        self._shell_palettes: dict[str, previews.ThemePalette] = {}
        self._filter = "all"
        self._query = ""
        self._load_gen = 0

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(1020)
        clamp.set_margin_top(26)
        clamp.set_margin_bottom(36)
        clamp.set_margin_start(28)
        clamp.set_margin_end(28)
        self.set_child(clamp)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        clamp.set_child(root)

        # Header + Search
        search = make_search_entry("Search themes...", self._on_search_changed)
        root.append(
            make_page_header(
                "Themes",
                "Manage and apply desktop, shell, and window styles",
                right_widget=search,
            )
        )

        # Filter pills
        pills, _set_active = make_filter_pills(
            [
                ("all", "All"),
                ("user", "User Installed"),
                ("system", "System"),
                ("gtk3", "GTK3"),
                ("gtk4", "GTK4"),
                ("shell", "Shell"),
            ],
            on_select=self._on_filter_changed,
            initial="all",
        )
        root.append(pills)

        # Currently Applied panel
        applied_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        applied_panel.add_css_class("gtm-card")
        applied_lbl = Gtk.Label(label="Currently Applied")
        applied_lbl.set_xalign(0)
        applied_lbl.add_css_class("gtm-section-title")
        applied_panel.append(applied_lbl)

        self.applied_grid = Gtk.FlowBox()
        self.applied_grid.add_css_class("gtm-flowbox")
        self.applied_grid.set_selection_mode(Gtk.SelectionMode.NONE)
        self.applied_grid.set_homogeneous(True)
        self.applied_grid.set_min_children_per_line(1)
        self.applied_grid.set_max_children_per_line(3)
        self.applied_grid.set_column_spacing(12)
        self.applied_grid.set_row_spacing(10)
        applied_panel.append(self.applied_grid)
        root.append(applied_panel)

        self.gtk3_val, self.gtk3_swatch = self._make_applied_slot("Classic Apps (GTK3)", False)
        self.gtk4_val, self.gtk4_swatch = self._make_applied_slot("Modern Apps (GTK4)", False)
        self.shell_val, self.shell_swatch = self._make_applied_slot("Top Bar & Dock", True)

        # Installed Themes header + Open Folder
        open_btn = Gtk.Button()
        open_btn.add_css_class("flat")
        open_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        open_box.append(Gtk.Image.new_from_icon_name("folder-symbolic"))
        open_box.append(Gtk.Label(label="Open Folder"))
        open_btn.set_child(open_box)
        open_btn.set_tooltip_text("Open ~/.local/share/themes")
        open_btn.connect("clicked", lambda *_: self._open_themes_folder())

        self.count_lbl = Gtk.Label(label="0 themes")
        self.count_lbl.set_xalign(0)
        self.count_lbl.add_css_class("gtm-section-meta")

        list_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        list_hdr.append(make_section_header("Installed Themes", right_widget=open_btn))
        list_hdr.append(self.count_lbl)
        root.append(list_hdr)

        # 2-column card grid
        self.flow = Gtk.FlowBox()
        self.flow.add_css_class("gtm-flowbox")
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_homogeneous(True)
        self.flow.set_min_children_per_line(1)
        self.flow.set_max_children_per_line(2)
        self.flow.set_column_spacing(12)
        self.flow.set_row_spacing(12)
        root.append(self.flow)

        if not defer_refresh:
            self.refresh()

    def _make_applied_slot(self, title: str, is_shell: bool) -> tuple[Gtk.Label, Gtk.Box]:
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        card.add_css_class("gtm-inner-card")

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        text_box.set_hexpand(True)
        text_box.set_valign(Gtk.Align.CENTER)

        t = Gtk.Label(label=title)
        t.set_xalign(0)
        t.add_css_class("gtm-card-title")
        text_box.append(t)

        val = Gtk.Label(label="Default")
        val.set_xalign(0)
        val.set_max_width_chars(18)
        val.set_ellipsize(3)
        val.add_css_class("gtm-card-sub")
        text_box.append(val)
        card.append(text_box)

        swatch_box = Gtk.Box()
        swatch_box.set_valign(Gtk.Align.CENTER)
        card.append(swatch_box)

        self.applied_grid.append(card)
        return val, swatch_box

    def _on_search_changed(self, text: str) -> None:
        self._query = text.strip().lower()
        self._render_list()

    def _on_filter_changed(self, key: str) -> None:
        self._filter = key
        self._render_list()

    def refresh(self) -> None:
        self._load_gen += 1
        gen = self._load_gen
        self._all_themes = scanner.scan_gtk_themes()
        self._render_list()

        themes_snap = list(self._all_themes)

        def worker():
            pals: dict[str, previews.ThemePalette] = {}
            spals: dict[str, previews.ThemePalette] = {}
            for t in themes_snap:
                if gen != self._load_gen:
                    return
                pals[t.name] = previews.extract_theme_palette(t, is_shell=False)
                if t.has_shell:
                    spals[t.name] = previews.extract_theme_palette(t, is_shell=True)

            def _apply():
                if gen != self._load_gen:
                    return False
                self._palettes = pals
                self._shell_palettes = spals
                self._render_list()
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=worker, daemon=True).start()

    def _palette_for(self, name: str, is_shell: bool = False) -> previews.ThemePalette:
        if is_shell and name in self._shell_palettes:
            return self._shell_palettes[name]
        if name in self._palettes:
            return self._palettes[name]
        return previews.ThemePalette(
            bg="#26262b",
            header="#32303c",
            accent="#8b5cf6" if is_shell else "#6272a4",
            fg="#e4e4e7",
            dots=("#e4e4e7", "#a78bfa", "#5eead4") if is_shell else ("#e4e4e7", "#9ca3af", "#6b7280"),
        )

    def _replace_swatch(self, box: Gtk.Box, pal: previews.ThemePalette, is_shell: bool = False) -> None:
        while (c := box.get_first_child()) is not None:
            box.remove(c)
        box.append(make_theme_swatch(pal, width=48, height=34, is_shell=is_shell))

    def _matches(self, theme: scanner.InstalledTheme) -> bool:
        if self._query and self._query not in theme.name.lower():
            return False
        if self._filter == "user":
            return theme.is_user
        if self._filter == "system":
            return not theme.is_user
        if self._filter == "gtk3":
            return theme.has_gtk3
        if self._filter == "gtk4":
            return theme.has_gtk4
        if self._filter == "shell":
            return theme.has_shell
        return True

    def _render_list(self) -> None:
        active_gtk = gsettings.get_gtk_theme()
        active_shell = gsettings.get_shell_theme()
        active_gtk4 = installer.get_gtk4_override_theme()

        self.gtk3_val.set_text(active_gtk or "Not set")
        self.gtk4_val.set_text(active_gtk4 or "Default Libadwaita (none)")
        self.shell_val.set_text(active_shell or "Default")

        self._replace_swatch(self.gtk3_swatch, self._palette_for(active_gtk or ""), is_shell=False)
        self._replace_swatch(self.gtk4_swatch, self._palette_for(active_gtk4 or ""), is_shell=False)
        self._replace_swatch(self.shell_swatch, self._palette_for(active_shell or "", is_shell=True), is_shell=True)

        while (child := self.flow.get_first_child()) is not None:
            self.flow.remove(child)

        filtered = [t for t in self._all_themes if self._matches(t)]
        # Keep active themes near the top for easy inspection when viewing all
        self.count_lbl.set_text(f"{len(filtered)} theme" if len(filtered) == 1 else f"{len(filtered)} themes")

        if not filtered:
            self.flow.append(
                make_empty_card(
                    "No matching themes",
                    "Install a theme from Overview or clear the current filter.",
                )
            )
            return

        for theme in filtered:
            card = self._build_theme_card(theme, active_gtk, active_shell, active_gtk4)
            self.flow.append(card)

    def _build_theme_card(
        self,
        theme: scanner.InstalledTheme,
        active_gtk: str,
        active_shell: str,
        active_gtk4: str | None,
    ) -> Gtk.Box:
        is_gtk = theme.name == active_gtk
        is_shell = theme.name == active_shell
        is_gtk4 = theme.name == active_gtk4
        is_any_active = is_gtk or is_shell or is_gtk4

        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        card.add_css_class("gtm-theme-card")
        if is_gtk or is_gtk4:
            card.add_css_class("active")

        pal = self._palette_for(theme.name, is_shell=theme.has_shell and not theme.has_gtk3)
        swatch = make_theme_swatch(pal, width=54, height=44, is_shell=is_shell and not is_gtk)
        card.append(swatch)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name_lbl = Gtk.Label(label=esc(theme.name))
        name_lbl.set_use_markup(True)
        name_lbl.set_xalign(0)
        name_lbl.set_ellipsize(3)
        name_lbl.add_css_class("gtm-card-title")
        title_row.append(name_lbl)

        if is_gtk or is_gtk4:
            title_row.append(make_badge("Active", active=True))
        elif is_shell:
            title_row.append(make_badge("Shell", active=True))
        info.append(title_row)

        parts = []
        if theme.has_gtk3:
            parts.append("GTK3")
        if theme.has_gtk4:
            parts.append("GTK4")
        if theme.has_shell:
            parts.append("Shell")
        sub_txt = " • ".join(parts) if parts else "Theme"
        if not theme.is_user:
            sub_txt += " • System"
        sub_lbl = Gtk.Label(label=sub_txt)
        sub_lbl.set_xalign(0)
        sub_lbl.add_css_class("gtm-card-sub")
        info.append(sub_lbl)
        card.append(info)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        actions.set_valign(Gtk.Align.CENTER)

        if not (is_gtk or is_gtk4):
            apply_btn = Gtk.Button(label="Apply")
            apply_btn.add_css_class("gtm-btn-secondary")
            apply_btn.set_tooltip_text("Apply this theme to all supported parts")
            apply_btn.connect("clicked", lambda _b, t=theme: self._apply_full(t))
            actions.append(apply_btn)

        menu_btn = Gtk.MenuButton()
        menu_btn.set_icon_name("view-more-symbolic")
        menu_btn.add_css_class("flat")
        menu_btn.add_css_class("gtm-btn-icon")
        menu_btn.set_tooltip_text("More options (apply individually or uninstall)")

        popover = Gtk.Popover()
        pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pop_box.set_margin_top(6)
        pop_box.set_margin_bottom(6)
        pop_box.set_margin_start(6)
        pop_box.set_margin_end(6)

        if is_gtk or is_gtk4:
            b_all = Gtk.Button(label="Re-apply to All Supported Parts")
            b_all.add_css_class("flat")
            b_all.connect("clicked", lambda _b, t=theme, p=popover: (p.popdown(), self._apply_full(t)))
            pop_box.append(b_all)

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

        for child_btn in list(self._iter_children(pop_box)):
            if isinstance(child_btn, Gtk.Button) and isinstance(child_btn.get_child(), Gtk.Label):
                child_btn.get_child().set_xalign(0)

        popover.set_child(pop_box)
        menu_btn.set_popover(popover)
        actions.append(menu_btn)

        card.append(actions)
        return card

    def _iter_children(self, box: Gtk.Box):
        c = box.get_first_child()
        while c is not None:
            yield c
            c = c.get_next_sibling()

    def _open_themes_folder(self) -> None:
        installer.USER_THEMES_DIR.mkdir(parents=True, exist_ok=True)
        Gio.AppInfo.launch_default_for_uri(installer.USER_THEMES_DIR.resolve().as_uri(), None)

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
