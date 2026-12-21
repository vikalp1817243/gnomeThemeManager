"""Fonts & Wallpapers management page."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GdkPixbuf, GLib, Gtk

from ...core import gsettings, installer, scanner
from ..utils import esc

_THUMB_CACHE: dict[Path, Gdk.Texture] = {}


class FontsWallpapersPage(Gtk.ScrolledWindow):
    """Manage desktop fonts, text scaling, user font packs, and wallpapers."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self._font_rows: list[Gtk.Widget] = []
        self._user_wall_rows: list[Gtk.Widget] = []
        self._sys_wall_rows: list[Gtk.Widget] = []
        self._thumb_gen = 0

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(860)
        clamp.set_margin_top(20)
        clamp.set_margin_bottom(32)
        clamp.set_margin_start(18)
        clamp.set_margin_end(18)
        self.set_child(clamp)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        clamp.set_child(root)

        # ------------------------------------------------------------------
        # 1. System Font Settings
        # ------------------------------------------------------------------
        font_group = Adw.PreferencesGroup()
        font_group.set_title("Typography &amp; Fonts")
        font_group.set_description("Enter font name + size (e.g. 'Inter 11' or 'JetBrains Mono 11') and press Enter or Apply.")
        root.append(font_group)

        self.iface_font_row = self._make_font_entry_row("Interface Font", gsettings.set_interface_font)
        self.doc_font_row = self._make_font_entry_row("Document Font", gsettings.set_document_font)
        self.mono_font_row = self._make_font_entry_row("Monospace Font", gsettings.set_monospace_font)
        font_group.add(self.iface_font_row)
        font_group.add(self.doc_font_row)
        font_group.add(self.mono_font_row)

        self.scale_row = Adw.SpinRow.new_with_range(0.75, 2.0, 0.05)
        self.scale_row.set_digits(2)
        self.scale_row.set_title("Text Scaling Factor")
        self.scale_row.set_subtitle("Adjust global font scaling (default 1.00)")
        self._scale_handler_id = self.scale_row.connect("notify::value", self._on_scale_changed)
        font_group.add(self.scale_row)

        # User-installed font packs
        self.user_fonts_group = Adw.PreferencesGroup()
        self.user_fonts_group.set_title("User-Installed Font Packs (~/.local/share/fonts)")
        root.append(self.user_fonts_group)

        # ------------------------------------------------------------------
        # 2. Currently Applied Wallpaper + User vs System Wallpapers
        # ------------------------------------------------------------------
        active_wall_group = Adw.PreferencesGroup(title="Currently Applied Wallpaper")
        self.active_wall_row = Adw.ActionRow(title="Desktop Background")
        active_wall_group.add(self.active_wall_row)
        root.append(active_wall_group)

        self.user_wall_group = Adw.PreferencesGroup()
        self.user_wall_group.set_title("User-Installed Wallpapers (~/.local/share/backgrounds)")
        self.user_wall_group.set_description("Wallpapers you added through this app.")
        root.append(self.user_wall_group)

        self.sys_wall_group = Adw.PreferencesGroup()
        self.sys_wall_group.set_title("System / Built-in Wallpapers (/usr/share/backgrounds)")
        self.sys_wall_group.set_description("Default Ubuntu wallpapers.")
        root.append(self.sys_wall_group)

        if not defer_refresh:
            self.refresh()

    def _make_font_entry_row(self, title: str, setter: Callable[[str], None]) -> Adw.EntryRow:
        row = Adw.EntryRow()
        row.set_title(title)
        row.set_show_apply_button(True)
        row.connect("apply", lambda r: self._apply_font(title, r.get_text().strip(), setter))
        return row

    def _apply_font(self, label: str, value: str, setter: Callable[[str], None]) -> None:
        if not value:
            self.on_toast(f"{label} cannot be empty.")
            return
        try:
            setter(value)
            self.on_toast(f"{label} set to '{value}'")
        except Exception as exc:
            self.on_toast(f"Failed to set {label}: {exc}")

    def _on_scale_changed(self, row: Adw.SpinRow, _pspec) -> None:
        try:
            val = float(row.get_value())
            gsettings.set_text_scaling(val)
            self.on_toast(f"Text scaling set to {val:.2f}")
        except Exception as exc:
            self.on_toast(f"Error: {exc}")

    def refresh(self) -> None:
        self._thumb_gen += 1
        current_gen = self._thumb_gen

        self.iface_font_row.set_text(gsettings.get_interface_font())
        self.doc_font_row.set_text(gsettings.get_document_font())
        self.mono_font_row.set_text(gsettings.get_monospace_font())

        scale = gsettings.get_text_scaling()
        self.scale_row.handler_block(self._scale_handler_id)
        self.scale_row.set_value(scale)
        self.scale_row.handler_unblock(self._scale_handler_id)

        # User font packs
        for r in self._font_rows:
            self.user_fonts_group.remove(r)
        self._font_rows.clear()

        font_items = scanner.scan_user_font_folders()
        if not font_items:
            row = Adw.ActionRow(title="No custom user fonts installed yet")
            row.set_subtitle("Drop .ttf / .otf files or a font archive on the Install tab.")
            self.user_fonts_group.add(row)
            self._font_rows.append(row)
        else:
            for fp in font_items:
                row = Adw.ActionRow(title=esc(fp.name))
                row.set_subtitle(esc(str(fp)))
                del_btn = Gtk.Button.new_from_icon_name("user-trash-symbolic")
                del_btn.add_css_class("destructive-action")
                del_btn.set_valign(Gtk.Align.CENTER)
                del_btn.connect("clicked", lambda _b, p=fp: self._delete_user_item(p))
                row.add_suffix(del_btn)
                self.user_fonts_group.add(row)
                self._font_rows.append(row)

        # Wallpapers: User vs System
        for r in self._user_wall_rows:
            self.user_wall_group.remove(r)
        self._user_wall_rows.clear()
        for r in self._sys_wall_rows:
            self.sys_wall_group.remove(r)
        self._sys_wall_rows.clear()

        wallpapers = scanner.scan_wallpapers()
        active_uri = gsettings.get_wallpaper(dark=False)
        self.active_wall_row.set_subtitle(esc(active_uri or "Default"))

        user_walls = [w for w in wallpapers if w.is_user]
        sys_walls = [w for w in wallpapers if not w.is_user]

        pending_thumbs: list[tuple[Gtk.Picture, Path]] = []
        self._populate_wall_group(
            self.user_wall_group,
            self._user_wall_rows,
            user_walls,
            active_uri,
            empty_msg="No user-installed wallpapers yet — add one on the Install tab.",
            pending_thumbs=pending_thumbs,
        )
        self._populate_wall_group(
            self.sys_wall_group,
            self._sys_wall_rows,
            sys_walls[:30],
            active_uri,
            empty_msg="No system wallpapers found.",
            pending_thumbs=pending_thumbs,
        )

        if pending_thumbs:
            self._load_thumbs_async(pending_thumbs, current_gen)

    def _populate_wall_group(
        self,
        group: Adw.PreferencesGroup,
        rows_list: list[Gtk.Widget],
        items: list[scanner.InstalledWallpaper],
        active_uri: str,
        empty_msg: str,
        pending_thumbs: list[tuple[Gtk.Picture, Path]],
    ) -> None:
        if not items:
            row = Adw.ActionRow(title=empty_msg)
            group.add(row)
            rows_list.append(row)
            return

        for wp in items:
            row = Adw.ActionRow(title=esc(wp.name))
            is_active = wp.path.resolve().as_uri() == active_uri
            row.set_subtitle(esc("Active" if is_active else str(wp.path.parent)))

            thumb = Gtk.Picture()
            thumb.set_size_request(64, 40)
            thumb.set_content_fit(Gtk.ContentFit.COVER)
            thumb.set_valign(Gtk.Align.CENTER)
            cached = _THUMB_CACHE.get(wp.path)
            if cached is not None:
                thumb.set_paintable(cached)
            else:
                pending_thumbs.append((thumb, wp.path))
            row.add_prefix(thumb)

            btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            btn_box.set_valign(Gtk.Align.CENTER)

            apply_btn = Gtk.Button(label="Active" if is_active else "Apply")
            if not is_active:
                apply_btn.add_css_class("suggested-action")
            apply_btn.connect("clicked", lambda _b, w=wp: self._apply_wallpaper(w))
            btn_box.append(apply_btn)

            if wp.is_user:
                del_btn = Gtk.Button.new_from_icon_name("user-trash-symbolic")
                del_btn.add_css_class("destructive-action")
                del_btn.connect("clicked", lambda _b, p=wp.path: self._delete_user_item(p))
                btn_box.append(del_btn)

            row.add_suffix(btn_box)
            group.add(row)
            rows_list.append(row)

    def _load_thumbs_async(self, items: list[tuple[Gtk.Picture, Path]], gen: int) -> None:
        def worker():
            for pic, img_path in items:
                if gen != self._thumb_gen:
                    return
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(img_path), 96, 60, True)
                    if pb is None:
                        continue
                    tex = Gdk.Texture.new_for_pixbuf(pb)
                    _THUMB_CACHE[img_path] = tex

                    def _apply(p=pic, t=tex, g=gen):
                        if g == self._thumb_gen:
                            p.set_paintable(t)
                        return False

                    GLib.idle_add(_apply)
                except Exception:
                    continue

        threading.Thread(target=worker, daemon=True).start()

    def _apply_wallpaper(self, wp: scanner.InstalledWallpaper) -> None:
        try:
            gsettings.set_wallpaper(wp.path, both=True)
            self.on_toast(f"Wallpaper set to '{wp.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Failed to set wallpaper: {exc}")

    def _delete_user_item(self, path) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading(f"Remove '{path.name}'?")
        dialog.set_body(f"This permanently deletes {path}.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Remove")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._confirm_delete_user_item(r, path))
        dialog.present(self.get_root())

    def _confirm_delete_user_item(self, response: str, path) -> None:
        if response != "delete":
            return
        try:
            installer.uninstall_user_path(path)
            self.on_toast(f"Removed '{path.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Delete failed: {exc}")
