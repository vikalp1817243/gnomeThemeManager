"""Icon Themes & Cursor Themes browser page."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from ...core import gsettings, installer, scanner
from ..utils import esc


class IconsCursorsPage(Gtk.ScrolledWindow):
    """Browse and apply Icon Themes and Cursor Themes."""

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
        self._user_icon_rows: list[Gtk.Widget] = []
        self._sys_icon_rows: list[Gtk.Widget] = []
        self._user_cursor_rows: list[Gtk.Widget] = []
        self._sys_cursor_rows: list[Gtk.Widget] = []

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

        # Currently Applied
        active_group = Adw.PreferencesGroup(title="Currently Applied Icons &amp; Cursors")
        root.append(active_group)

        self.active_icon_row = Adw.ActionRow(title="Folders &amp; App Icons")
        self.active_cursor_row = Adw.ActionRow(title="Mouse Pointer (Cursor)")
        active_group.add(self.active_icon_row)
        active_group.add(self.active_cursor_row)

        self.cursor_size_row = Adw.SpinRow.new_with_range(16, 96, 4)
        self.cursor_size_row.set_title("Cursor Size (px)")
        self.cursor_size_row.set_subtitle("Default is 24px; 32px–48px works great on HiDPI screens")
        self._size_handler_id = self.cursor_size_row.connect("notify::value", self._on_cursor_size_changed)
        active_group.add(self.cursor_size_row)

        # Search
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search icon themes and cursor themes...")
        self.search_entry.connect("search-changed", lambda *_: self._render())
        root.append(self.search_entry)

        # Icon themes: User vs System
        self.user_icon_group = Adw.PreferencesGroup(
            title="User-Installed Icon Themes (~/.local/share/icons)",
            description="Icon packs you added through this app or placed in your home folder.",
        )
        root.append(self.user_icon_group)

        self.sys_icon_group = Adw.PreferencesGroup(
            title="System / Built-in Icon Themes (/usr/share/icons)",
            description="Default Ubuntu and system-wide icon packs.",
        )
        root.append(self.sys_icon_group)

        # Cursor themes: User vs System
        self.user_cursor_group = Adw.PreferencesGroup(
            title="User-Installed Cursor Themes (~/.local/share/icons)",
            description="Mouse pointer packs you added.",
        )
        root.append(self.user_cursor_group)

        self.sys_cursor_group = Adw.PreferencesGroup(
            title="System / Built-in Cursor Themes (/usr/share/icons)",
            description="Default Ubuntu and system-wide cursor packs.",
        )
        root.append(self.sys_cursor_group)

        if not defer_refresh:
            self.refresh()

    def refresh(self) -> None:
        self._icons, self._cursors = scanner.scan_icon_and_cursor_themes()
        size = gsettings.get_cursor_size()
        self.cursor_size_row.handler_block(self._size_handler_id)
        self.cursor_size_row.set_value(size)
        self.cursor_size_row.handler_unblock(self._size_handler_id)
        self._render()

    def _clear_group(self, group: Adw.PreferencesGroup, rows: list[Gtk.Widget]) -> None:
        for r in rows:
            group.remove(r)
        rows.clear()

    def _render(self) -> None:
        self._clear_group(self.user_icon_group, self._user_icon_rows)
        self._clear_group(self.sys_icon_group, self._sys_icon_rows)
        self._clear_group(self.user_cursor_group, self._user_cursor_rows)
        self._clear_group(self.sys_cursor_group, self._sys_cursor_rows)

        query = self.search_entry.get_text().strip().lower()
        active_icon = gsettings.get_icon_theme()
        active_cursor = gsettings.get_cursor_theme()

        self.active_icon_row.set_subtitle(esc(active_icon or "Not set"))
        self.active_cursor_row.set_subtitle(esc(f"{active_cursor or 'Default'} ({gsettings.get_cursor_size()}px)"))

        filtered_icons = [
            t for t in self._icons if not query or query in t.name.lower() or query in t.display_name.lower()
        ]
        user_icons = [t for t in filtered_icons if t.is_user]
        sys_icons = [t for t in filtered_icons if not t.is_user]

        self._populate_group(
            self.user_icon_group,
            self._user_icon_rows,
            user_icons,
            is_cursor=False,
            active_name=active_icon,
            empty_msg="No user-installed icon themes yet — add one on the Install tab.",
        )
        self._populate_group(
            self.sys_icon_group,
            self._sys_icon_rows,
            sys_icons,
            is_cursor=False,
            active_name=active_icon,
            empty_msg="No matching system icon themes.",
        )

        filtered_cursors = [
            t for t in self._cursors if not query or query in t.name.lower() or query in t.display_name.lower()
        ]
        user_cursors = [t for t in filtered_cursors if t.is_user]
        sys_cursors = [t for t in filtered_cursors if not t.is_user]

        self._populate_group(
            self.user_cursor_group,
            self._user_cursor_rows,
            user_cursors,
            is_cursor=True,
            active_name=active_cursor,
            empty_msg="No user-installed cursor themes yet — add one on the Install tab.",
        )
        self._populate_group(
            self.sys_cursor_group,
            self._sys_cursor_rows,
            sys_cursors,
            is_cursor=True,
            active_name=active_cursor,
            empty_msg="No matching system cursor themes.",
        )

    def _populate_group(
        self,
        group: Adw.PreferencesGroup,
        rows_list: list[Gtk.Widget],
        items: list[scanner.InstalledIconTheme],
        is_cursor: bool,
        active_name: str,
        empty_msg: str,
    ) -> None:
        if not items:
            row = Adw.ActionRow(title=empty_msg)
            group.add(row)
            rows_list.append(row)
            return

        for item in items:
            row = self._build_row(item, is_cursor=is_cursor, is_active=(item.name == active_name))
            group.add(row)
            rows_list.append(row)

    def _build_row(
        self,
        item: scanner.InstalledIconTheme,
        is_cursor: bool,
        is_active: bool,
    ) -> Adw.ActionRow:
        row = Adw.ActionRow()
        title_str = item.display_name if item.display_name != item.name else item.name
        row.set_title(esc(title_str))
        sub = f"{item.name}"
        if is_active:
            sub += "  [Active]"
        row.set_subtitle(esc(sub))

        if not is_cursor:
            preview_path = scanner.find_icon_preview(item.path)
            if preview_path is not None:
                img = Gtk.Image.new_from_file(str(preview_path))
                img.set_pixel_size(32)
                img.set_valign(Gtk.Align.CENTER)
                row.add_prefix(img)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_valign(Gtk.Align.CENTER)

        apply_btn = Gtk.Button(label="Active" if is_active else "Apply")
        if not is_active:
            apply_btn.add_css_class("suggested-action")
        apply_btn.connect(
            "clicked",
            lambda _b, it=item, cur=is_cursor: self._apply(it, cur),
        )
        btn_box.append(apply_btn)

        if item.is_user:
            del_btn = Gtk.Button.new_from_icon_name("user-trash-symbolic")
            del_btn.add_css_class("destructive-action")
            del_btn.set_tooltip_text("Uninstall")
            del_btn.connect("clicked", lambda _b, it=item: self._delete(it))
            btn_box.append(del_btn)

        row.add_suffix(btn_box)
        return row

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

    def _on_cursor_size_changed(self, row: Adw.SpinRow, _pspec) -> None:
        try:
            val = int(row.get_value())
            gsettings.set_cursor_size(val)
            self.on_toast(f"Cursor size set to {val}px")
            self.refresh()
        except Exception as exc:
            self.on_toast(f"Error: {exc}")
