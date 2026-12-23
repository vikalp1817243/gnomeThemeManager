"""Icon Themes & Cursor Themes browser page with multi-icon & Xcursor previews."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from ...core import gsettings, installer, previews, scanner
from ..utils import esc
from ..widgets import (
    StepperSlider,
    make_badge,
    make_empty_card,
    make_filter_pills,
    make_page_header,
    make_search_entry,
    make_section_header,
)


class IconsCursorsPage(Gtk.ScrolledWindow):
    """Browse and apply Icon Themes and Cursor Themes in 2-column card grids."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self._icons: list[scanner.InstalledIconTheme] = []
        self._cursors: list[scanner.InstalledIconTheme] = []
        self._icon_previews: dict[str, list[Path]] = {}
        self._cursor_textures: dict[str, object] = {}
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

        search = make_search_entry("Search icon themes...", self._on_search_changed)
        root.append(
            make_page_header(
                "Icons & Cursors",
                "Change desktop icon packs and mouse pointer styles",
                right_widget=search,
            )
        )

        pills, _set_active = make_filter_pills(
            [
                ("all", "All"),
                ("icons", "Icon Themes"),
                ("cursors", "Cursors"),
                ("user", "User Installed"),
                ("system", "System"),
            ],
            on_select=self._on_filter_changed,
            initial="all",
        )
        root.append(pills)

        # Currently Applied panel (2 inner cards)
        applied_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        applied_card.add_css_class("gtm-card")
        applied_t = Gtk.Label(label="Currently Applied")
        applied_t.set_xalign(0)
        applied_t.add_css_class("gtm-section-title")
        applied_card.append(applied_t)

        applied_grid = Gtk.FlowBox()
        applied_grid.add_css_class("gtm-flowbox")
        applied_grid.set_selection_mode(Gtk.SelectionMode.NONE)
        applied_grid.set_homogeneous(True)
        applied_grid.set_min_children_per_line(1)
        applied_grid.set_max_children_per_line(2)
        applied_grid.set_column_spacing(12)
        applied_grid.set_row_spacing(10)
        applied_card.append(applied_grid)

        # Left: active icon theme + 4 preview icons
        icon_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        icon_slot.add_css_class("gtm-inner-card")
        self.active_icon_lbl = Gtk.Label()
        self.active_icon_lbl.set_xalign(0)
        self.active_icon_lbl.set_max_width_chars(24)
        self.active_icon_lbl.set_ellipsize(3)
        self.active_icon_lbl.set_markup("<b>Folders &amp; App Icons</b>")
        icon_slot.append(self.active_icon_lbl)
        self.active_icons_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        icon_slot.append(self.active_icons_strip)
        applied_grid.append(icon_slot)

        # Right: active cursor theme + Xcursor preview + slider
        cur_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        cur_slot.add_css_class("gtm-inner-card")
        self.active_cur_lbl = Gtk.Label()
        self.active_cur_lbl.set_xalign(0)
        self.active_cur_lbl.set_max_width_chars(24)
        self.active_cur_lbl.set_ellipsize(3)
        self.active_cur_lbl.set_markup("<b>Mouse Pointer (Cursor)</b>")
        cur_slot.append(self.active_cur_lbl)

        cur_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.active_cur_img_box = Gtk.Box()
        self.active_cur_img_box.set_size_request(34, 34)
        self.active_cur_img_box.set_valign(Gtk.Align.CENTER)
        cur_row.append(self.active_cur_img_box)

        self.cursor_slider = StepperSlider(
            min_val=16,
            max_val=96,
            step=4,
            value=24,
            fmt_fn=lambda v: f"{int(v)} px",
            on_commit=self._on_cursor_size_changed,
            label_prefix="Size: ",
            debounce_ms=110,
        )
        self.cursor_slider.set_hexpand(True)
        cur_row.append(self.cursor_slider)
        cur_slot.append(cur_row)
        applied_grid.append(cur_slot)

        root.append(applied_card)

        # Four section boxes (shown/hidden by filter pill)
        self.user_icon_sec, self.user_icon_flow = self._make_grid_section(
            "User-Installed Icon Themes", "~/.local/share/icons"
        )
        self.sys_icon_sec, self.sys_icon_flow = self._make_grid_section(
            "System / Built-in Icon Themes", "/usr/share/icons"
        )
        self.user_cur_sec, self.user_cur_flow = self._make_grid_section(
            "User-Installed Cursor Themes", "~/.local/share/icons"
        )
        self.sys_cur_sec, self.sys_cur_flow = self._make_grid_section(
            "System / Built-in Cursor Themes", "/usr/share/icons"
        )
        for sec in (self.user_icon_sec, self.sys_icon_sec, self.user_cur_sec, self.sys_cur_sec):
            root.append(sec)

        if not defer_refresh:
            self.refresh()

    def _make_grid_section(self, title: str, path_sub: str) -> tuple[Gtk.Box, Gtk.FlowBox]:
        sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sec.append(make_section_header(title, path_sub))
        flow = Gtk.FlowBox()
        flow.add_css_class("gtm-flowbox")
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(2)
        flow.set_column_spacing(12)
        flow.set_row_spacing(12)
        sec.append(flow)
        return sec, flow

    def _on_search_changed(self, text: str) -> None:
        self._query = text.strip().lower()
        self._render()

    def _on_filter_changed(self, key: str) -> None:
        self._filter = key
        self._render()

    def refresh(self) -> None:
        self._load_gen += 1
        gen = self._load_gen
        self._icons, self._cursors = scanner.scan_icon_and_cursor_themes()
        self.cursor_slider.set_value_silent(gsettings.get_cursor_size())
        self._render()

        icons_snap = list(self._icons)
        cursors_snap = list(self._cursors)

        def worker():
            iprev: dict[str, list[Path]] = {}
            ctex: dict[str, object] = {}
            for item in icons_snap:
                if gen != self._load_gen:
                    return
                iprev[item.name] = previews.find_icon_previews(item.path, limit=4)
            for item in cursors_snap:
                if gen != self._load_gen:
                    return
                tex = previews.load_cursor_texture(item.path, target_size=36)
                if tex is not None:
                    ctex[item.name] = tex

            def _apply():
                if gen != self._load_gen:
                    return False
                self._icon_previews = iprev
                self._cursor_textures = ctex
                self._render()
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=worker, daemon=True).start()

    def _render(self) -> None:
        active_icon = gsettings.get_icon_theme()
        active_cursor = gsettings.get_cursor_theme()

        self.active_icon_lbl.set_markup(
            f"<b>Folders &amp; App Icons</b>  •  <span alpha='70%'>{esc(active_icon or 'Not set')}</span>"
        )
        self.active_cur_lbl.set_markup(
            f"<b>Mouse Pointer (Cursor)</b>  •  <span alpha='70%'>{esc(active_cursor or 'Default')}</span>"
        )

        # Active icons strip (up to 4)
        while (c := self.active_icons_strip.get_first_child()) is not None:
            self.active_icons_strip.remove(c)
        active_paths = self._icon_previews.get(active_icon, [])
        if active_paths:
            for p in active_paths[:4]:
                img = Gtk.Image.new_from_file(str(p))
                img.set_pixel_size(32)
                self.active_icons_strip.append(img)
        else:
            ph = Gtk.Image.new_from_icon_name("folder-symbolic")
            ph.set_pixel_size(28)
            self.active_icons_strip.append(ph)

        # Active cursor image
        while (c := self.active_cur_img_box.get_first_child()) is not None:
            self.active_cur_img_box.remove(c)
        ctex = self._cursor_textures.get(active_cursor)
        if ctex is not None:
            pic = Gtk.Picture.new_for_paintable(ctex)
            pic.set_size_request(32, 32)
            pic.set_content_fit(Gtk.ContentFit.CONTAIN)
            self.active_cur_img_box.append(pic)
        else:
            ph = Gtk.Image.new_from_icon_name("input-mouse-symbolic")
            ph.set_pixel_size(24)
            self.active_cur_img_box.append(ph)

        show_icons = self._filter in ("all", "icons", "user", "system")
        show_cursors = self._filter in ("all", "cursors", "user", "system")
        show_user = self._filter in ("all", "icons", "cursors", "user")
        show_sys = self._filter in ("all", "icons", "cursors", "system")

        def _match(it: scanner.InstalledIconTheme) -> bool:
            if not self._query:
                return True
            return self._query in it.name.lower() or self._query in it.display_name.lower()

        u_icons = [t for t in self._icons if t.is_user and _match(t)]
        s_icons = [t for t in self._icons if not t.is_user and _match(t)]
        u_cur = [t for t in self._cursors if t.is_user and _match(t)]
        s_cur = [t for t in self._cursors if not t.is_user and _match(t)]

        self.user_icon_sec.set_visible(show_icons and show_user)
        self.sys_icon_sec.set_visible(show_icons and show_sys)
        self.user_cur_sec.set_visible(show_cursors and show_user)
        self.sys_cur_sec.set_visible(show_cursors and show_sys)

        self._fill_flow(self.user_icon_flow, u_icons, False, active_icon, "No user-installed icon themes yet.")
        self._fill_flow(self.sys_icon_flow, s_icons, False, active_icon, "No matching system icon themes.")
        self._fill_flow(self.user_cur_flow, u_cur, True, active_cursor, "No user-installed cursor themes yet.")
        self._fill_flow(self.sys_cur_flow, s_cur, True, active_cursor, "No matching system cursor themes.")

    def _fill_flow(
        self,
        flow: Gtk.FlowBox,
        items: list[scanner.InstalledIconTheme],
        is_cursor: bool,
        active_name: str,
        empty_msg: str,
    ) -> None:
        while (c := flow.get_first_child()) is not None:
            flow.remove(c)
        if not items:
            flow.append(make_empty_card(empty_msg))
            return
        for item in items:
            flow.append(self._build_card(item, is_cursor=is_cursor, is_active=(item.name == active_name)))

    def _build_card(
        self,
        item: scanner.InstalledIconTheme,
        is_cursor: bool,
        is_active: bool,
    ) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        card.add_css_class("gtm-theme-card")
        if is_active:
            card.add_css_class("active")

        # Preview area
        prev_box = Gtk.Box()
        prev_box.set_valign(Gtk.Align.CENTER)
        prev_box.set_halign(Gtk.Align.CENTER)
        if not is_cursor:
            paths = self._icon_previews.get(item.name, [])
            if is_active and len(paths) >= 4:
                grid = Gtk.Grid()
                grid.set_row_spacing(3)
                grid.set_column_spacing(3)
                for idx, p in enumerate(paths[:4]):
                    im = Gtk.Image.new_from_file(str(p))
                    im.set_pixel_size(22)
                    grid.attach(im, idx % 2, idx // 2, 1, 1)
                prev_box.append(grid)
            elif paths:
                im = Gtk.Image.new_from_file(str(paths[0]))
                im.set_pixel_size(40)
                prev_box.append(im)
            else:
                im = Gtk.Image.new_from_icon_name("folder-symbolic")
                im.set_pixel_size(34)
                prev_box.append(im)
        else:
            tex = self._cursor_textures.get(item.name)
            if tex is not None:
                pic = Gtk.Picture.new_for_paintable(tex)
                pic.set_size_request(38, 38)
                pic.set_content_fit(Gtk.ContentFit.CONTAIN)
                prev_box.append(pic)
            else:
                im = Gtk.Image.new_from_icon_name("input-mouse-symbolic")
                im.set_pixel_size(32)
                prev_box.append(im)
        card.append(prev_box)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        display_title = item.display_name if item.display_name != item.name else item.name
        tl = Gtk.Label(label=esc(display_title))
        tl.set_use_markup(True)
        tl.set_xalign(0)
        tl.set_ellipsize(3)
        tl.add_css_class("gtm-card-title")
        title_row.append(tl)
        if is_active:
            title_row.append(make_badge("Active", active=True))
        info.append(title_row)

        sub = f"{item.name} • User theme" if item.is_user else ("Default Ubuntu icon pack" if item.name == "Yaru" and not is_cursor else item.name)
        sl = Gtk.Label(label=esc(sub))
        sl.set_use_markup(True)
        sl.set_xalign(0)
        sl.set_ellipsize(3)
        sl.add_css_class("gtm-card-sub")
        info.append(sl)
        card.append(info)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        actions.set_valign(Gtk.Align.CENTER)

        if not is_active:
            apply_btn = Gtk.Button(label="Apply")
            apply_btn.add_css_class("gtm-btn-secondary")
            apply_btn.connect("clicked", lambda _b, it=item, cur=is_cursor: self._apply(it, cur))
            actions.append(apply_btn)

        if item.is_user:
            menu_btn = Gtk.MenuButton()
            menu_btn.set_icon_name("view-more-symbolic")
            menu_btn.add_css_class("flat")
            menu_btn.add_css_class("gtm-btn-icon")
            pop = Gtk.Popover()
            pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            pbox.set_margin_top(6)
            pbox.set_margin_bottom(6)
            pbox.set_margin_start(6)
            pbox.set_margin_end(6)
            del_b = Gtk.Button(label="Uninstall")
            del_b.add_css_class("flat")
            del_b.add_css_class("destructive-action")
            del_b.connect("clicked", lambda _b, it=item, p=pop: (p.popdown(), self._delete(it)))
            pbox.append(del_b)
            pop.set_child(pbox)
            menu_btn.set_popover(pop)
            actions.append(menu_btn)

        card.append(actions)
        return card

    def _apply(self, item: scanner.InstalledIconTheme, is_cursor: bool) -> None:
        try:
            if is_cursor:
                gsettings.set_cursor_theme(item.name)
                self.on_toast(f"Applied cursor theme: {item.name}")
            else:
                gsettings.set_icon_theme(item.name)
                self.on_toast(f"Applied icon theme: {item.name}")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Failed: {exc}")

    def _delete(self, item: scanner.InstalledIconTheme) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading(f"Uninstall '{item.name}'?")
        dialog.set_body(f"This permanently removes {item.path}.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Uninstall")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._confirm_delete(r, item))
        dialog.present(self.get_root())

    def _confirm_delete(self, response: str, item: scanner.InstalledIconTheme) -> None:
        if response != "delete":
            return
        try:
            installer.uninstall_user_path(item.path)
            self.on_toast(f"Uninstalled '{item.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Delete failed: {exc}")

    def _on_cursor_size_changed(self, value: float) -> None:
        try:
            val = int(round(value))
            gsettings.set_cursor_size(val)
            self.on_toast(f"Cursor size set to {val}px")
        except Exception as exc:
            self.on_toast(f"Error: {exc}")
