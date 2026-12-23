"""Dedicated Wallpapers management page (7th sidebar section)."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

from ...core import gsettings, installer, scanner
from ..utils import esc
from ..widgets import (
    make_badge,
    make_empty_card,
    make_filter_pills,
    make_page_header,
    make_search_entry,
    make_section_header,
)

_THUMB_CACHE: dict[Path, Gdk.Texture] = {}


class WallpapersPage(Gtk.ScrolledWindow):
    """Browse, preview, install, apply, and remove desktop wallpapers."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        get_parent_window: Callable[[], Gtk.Window],
        on_install_file: Optional[Callable[[Path], None]] = None,
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self.get_parent_window = get_parent_window
        self.on_install_file = on_install_file
        self._all_walls: list[scanner.InstalledWallpaper] = []
        self._filter = "all"
        self._query = ""
        self._thumb_gen = 0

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

        right_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        search = make_search_entry("Search wallpapers...", self._on_search_changed)
        right_hdr.append(search)
        add_btn = Gtk.Button(label="+ Add")
        add_btn.add_css_class("gtm-btn-primary")
        add_btn.set_tooltip_text("Copy a wallpaper image permanently into ~/.local/share/backgrounds")
        add_btn.connect("clicked", lambda *_: self._pick_wallpaper())
        right_hdr.append(add_btn)

        root.append(
            make_page_header(
                "Wallpapers",
                "Apply desktop backgrounds and manage saved wallpaper images",
                right_widget=right_hdr,
            )
        )

        pills, _set_active = make_filter_pills(
            [
                ("all", "All"),
                ("user", "User Installed"),
                ("system", "System"),
            ],
            on_select=self._on_filter_changed,
            initial="all",
        )
        root.append(pills)

        # Currently Applied Banner Card
        self.active_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.active_card.add_css_class("gtm-card")

        active_frame = Gtk.AspectFrame(xalign=0.5, yalign=0.5, ratio=16.0 / 10.0, obey_child=False)
        active_frame.set_size_request(216, 135)
        active_frame.set_overflow(Gtk.Overflow.HIDDEN)
        active_frame.add_css_class("gtm-wall-thumb-bg")
        self.active_pic = Gtk.Picture()
        self.active_pic.set_can_shrink(True)
        self.active_pic.set_content_fit(Gtk.ContentFit.CONTAIN)
        self.active_pic.add_css_class("gtm-wall-thumb")
        active_frame.set_child(self.active_pic)
        self.active_card.append(active_frame)

        act_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        act_info.set_hexpand(True)
        act_info.set_valign(Gtk.Align.CENTER)
        act_cap = Gtk.Label(label="Currently Applied")
        act_cap.set_xalign(0)
        act_cap.add_css_class("gtm-metric-label")
        act_info.append(act_cap)
        self.active_name_lbl = Gtk.Label(label="Default")
        self.active_name_lbl.set_xalign(0)
        self.active_name_lbl.set_ellipsize(3)
        self.active_name_lbl.add_css_class("gtm-section-title")
        act_info.append(self.active_name_lbl)
        self.active_path_lbl = Gtk.Label(label="")
        self.active_path_lbl.set_xalign(0)
        self.active_path_lbl.set_ellipsize(3)
        self.active_path_lbl.add_css_class("gtm-card-sub")
        act_info.append(self.active_path_lbl)
        self.active_card.append(act_info)
        root.append(self.active_card)

        # User-installed grid
        self.user_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.user_sec.append(make_section_header("User-Installed Wallpapers", "~/.local/share/backgrounds"))
        self.user_grid = self._make_grid()
        self.user_sec.append(self.user_grid)
        root.append(self.user_sec)

        # System grid
        self.sys_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.sys_sec.append(make_section_header("System / Built-in Wallpapers", "/usr/share/backgrounds"))
        self.sys_grid = self._make_grid()
        self.sys_sec.append(self.sys_grid)
        root.append(self.sys_sec)

        if not defer_refresh:
            self.refresh()

    def _make_grid(self) -> Gtk.Grid:
        grid = Gtk.Grid()
        grid.set_column_homogeneous(True)
        grid.set_column_spacing(14)
        grid.set_row_spacing(14)
        grid.set_hexpand(True)
        return grid

    def _pick_wallpaper(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Wallpaper Image or Archive")
        flt = Gtk.FileFilter()
        flt.set_name("Images & Archives")
        for pat in ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.zip", "*.tar.gz", "*.tar.xz"):
            flt.add_pattern(pat)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        dialog.set_filters(store)
        dialog.open(self.get_parent_window(), None, self._on_wall_picked)

    def _on_wall_picked(self, dialog: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
        try:
            gfile = dialog.open_finish(res)
            if gfile and gfile.get_path() and self.on_install_file is not None:
                self.on_install_file(Path(gfile.get_path()))
        except Exception:
            pass

    def _on_search_changed(self, text: str) -> None:
        self._query = text.strip().lower()
        self._render()

    def _on_filter_changed(self, key: str) -> None:
        self._filter = key
        self._render()

    def refresh(self) -> None:
        self._all_walls = scanner.scan_wallpapers()
        self._render()

    def _render(self) -> None:
        self._thumb_gen += 1
        gen = self._thumb_gen
        pending: list[tuple[Gtk.Picture, Path, int, int]] = []

        active_uri = gsettings.get_wallpaper(dark=False)
        parsed = urlparse(active_uri)
        active_path: Optional[Path] = None
        if parsed.scheme == "file":
            p = Path(unquote(parsed.path))
            if p.is_file():
                active_path = p

        if active_path is not None:
            self.active_name_lbl.set_text(active_path.stem)
            self.active_path_lbl.set_text(str(active_path))
            cached = _THUMB_CACHE.get(active_path)
            if cached is not None:
                self.active_pic.set_paintable(cached)
            else:
                self.active_pic.set_paintable(None)
                pending.append((self.active_pic, active_path, 512, 320))
        else:
            self.active_name_lbl.set_text("Default")
            self.active_path_lbl.set_text(active_uri or "System background")
            self.active_pic.set_paintable(None)

        def _match(w: scanner.InstalledWallpaper) -> bool:
            return not self._query or self._query in w.name.lower()

        show_user = self._filter in ("all", "user")
        show_sys = self._filter in ("all", "system")
        self.user_sec.set_visible(show_user)
        self.sys_sec.set_visible(show_sys)

        if show_user:
            uw = [w for w in self._all_walls if w.is_user and _match(w)]
            self._fill_grid(self.user_grid, uw, active_uri, "No user-installed wallpapers yet.", pending)
        if show_sys:
            sw = [w for w in self._all_walls if not w.is_user and _match(w)][:48]
            self._fill_grid(self.sys_grid, sw, active_uri, "No matching system wallpapers.", pending)

        if pending:
            self._load_thumbs_async(pending, gen)

    def _fill_grid(
        self,
        grid: Gtk.Grid,
        items: list[scanner.InstalledWallpaper],
        active_uri: str,
        empty_msg: str,
        pending: list[tuple[Gtk.Picture, Path, int, int]],
    ) -> None:
        while (c := grid.get_first_child()) is not None:
            grid.remove(c)
        if not items:
            grid.attach(make_empty_card(empty_msg), 0, 0, 3, 1)
            return

        for idx, wp in enumerate(items):
            is_active = wp.path.resolve().as_uri() == active_uri

            tile = Gtk.Box()
            tile.add_css_class("gtm-wall-tile")
            tile.set_hexpand(True)
            tile.set_overflow(Gtk.Overflow.HIDDEN)
            if is_active:
                tile.add_css_class("active")

            overlay = Gtk.Overlay()
            overlay.set_hexpand(True)

            # Clickable full-bleed 3:2 photo tile
            btn = Gtk.Button()
            btn.set_has_frame(False)
            btn.set_hexpand(True)
            btn.add_css_class("gtm-wall-tile-btn")
            btn.set_tooltip_text(f"{wp.name} — Click to apply")
            btn.connect("clicked", lambda _b, w=wp: self._apply(w))

            pic = Gtk.Picture()
            pic.set_can_shrink(True)
            pic.set_hexpand(True)
            pic.set_size_request(-1, 180)
            pic.set_content_fit(Gtk.ContentFit.COVER)
            cached = _THUMB_CACHE.get(wp.path)
            if cached is not None:
                pic.set_paintable(cached)
            else:
                pending.append((pic, wp.path, 540, 360))
            btn.set_child(pic)
            overlay.set_child(btn)

            # Top-right circular 'x' remove button on user-installed wallpapers
            if wp.is_user:
                del_btn = Gtk.Button.new_from_icon_name("window-close-symbolic")
                del_btn.add_css_class("gtm-wall-close")
                del_btn.set_halign(Gtk.Align.END)
                del_btn.set_valign(Gtk.Align.START)
                del_btn.set_margin_top(8)
                del_btn.set_margin_end(8)
                del_btn.set_tooltip_text(f"Remove {wp.name}")
                del_btn.connect("clicked", lambda _b, p=wp.path: self._delete(p))
                overlay.add_overlay(del_btn)

            # Bottom-right purple circular checkmark on active wallpaper
            if is_active:
                chk = Gtk.Label(label="✓")
                chk.add_css_class("gtm-wall-check")
                chk.set_halign(Gtk.Align.END)
                chk.set_valign(Gtk.Align.END)
                chk.set_margin_bottom(8)
                chk.set_margin_end(8)
                chk.set_tooltip_text("Currently applied")
                overlay.add_overlay(chk)

            tile.append(overlay)
            grid.attach(tile, idx % 3, idx // 3, 1, 1)

    def _load_thumbs_async(self, items: list[tuple[Gtk.Picture, Path, int, int]], gen: int) -> None:
        def worker():
            for pic, img_path, tw, th in items:
                if gen != self._thumb_gen:
                    return
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(img_path), tw, th, True)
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

    def _apply(self, wp: scanner.InstalledWallpaper) -> None:
        try:
            gsettings.set_wallpaper(wp.path, both=True)
            self.on_toast(f"Wallpaper set to '{wp.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Failed to set wallpaper: {exc}")

    def _delete(self, path: Path) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading(f"Remove '{path.name}'?")
        dialog.set_body(f"This permanently deletes {path}.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Remove")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._confirm_delete(r, path))
        dialog.present(self.get_root())

    def _confirm_delete(self, response: str, path: Path) -> None:
        if response != "delete":
            return
        try:
            installer.uninstall_user_path(path)
            self.on_toast(f"Removed '{path.name}'")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Delete failed: {exc}")
