"""GNOME Extensions page with category filter pills and custom SVG icons."""

from __future__ import annotations

import threading
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk

from ...core import extensions
from ..utils import esc
from ..widgets import (
    make_badge,
    make_empty_card,
    make_filter_pills,
    make_page_header,
    make_search_entry,
    make_section_header,
)

_EXT_ICONS: dict[str, str] = {
    "user-theme@gnome-shell-extensions.gcampax.github.com": "gtm-ext-sliders-symbolic",
    "blur-my-shell@aunetx": "gtm-ext-blur-symbolic",
    "dash-to-dock@micxgx.gmail.com": "gtm-ext-dock-symbolic",
    "openbar@neuromorph": "gtm-ext-bar-symbolic",
    "just-perfection-desktop@just-perfection": "gtm-overview-symbolic",
    "rounded-window-corners@fxgn": "gtm-ext-corners-symbolic",
    "burn-my-windows@schneegans.github.com": "gtm-ext-flame-symbolic",
    "compiz-alike-magic-lamp-effect@hermes83.github.com": "gtm-ext-wave-symbolic",
}


class ExtensionsPage(Gtk.ScrolledWindow):
    """Browse curated theming extensions and toggle installed GNOME Shell extensions."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self._installed: dict[str, extensions.InstalledExtension] = {}
        self._filter = "all"
        self._query = ""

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

        search = make_search_entry("Search extensions...", self._on_search_changed)
        root.append(
            make_page_header(
                "Extensions",
                "Install or toggle extensions to customize GNOME Shell themes, blur, and docks",
                right_widget=search,
            )
        )

        pills, _set_active = make_filter_pills(
            [
                ("all", "All"),
                ("Essential", "Essential"),
                ("Visual Polish", "Visual Polish"),
                ("Layout & Dock", "Layout & Dock"),
                ("Effects", "Effects"),
            ],
            on_select=self._on_filter_changed,
            initial="all",
        )
        root.append(pills)

        # Curated extensions unified panel card
        self.curated_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.curated_card.add_css_class("gtm-card")
        note = Gtk.Label(label="Extensions modify interface layout, animations, and top bar appearance")
        note.set_xalign(0)
        note.add_css_class("gtm-card-sub")
        note.set_margin_bottom(8)
        self.curated_card.append(note)

        self.curated_rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.curated_card.append(self.curated_rows_box)
        root.append(self.curated_card)

        # All Installed Extensions below the fold
        self.installed_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.installed_sec.append(make_section_header("All Installed Extensions"))
        self.installed_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.installed_card.add_css_class("gtm-card")
        self.installed_rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.installed_card.append(self.installed_rows_box)
        self.installed_sec.append(self.installed_card)
        root.append(self.installed_sec)

        if not defer_refresh:
            self.refresh()

    def _on_search_changed(self, text: str) -> None:
        self._query = text.strip().lower()
        self._render()

    def _on_filter_changed(self, key: str) -> None:
        self._filter = key
        self._render()

    def refresh(self) -> None:
        self._installed = extensions.list_installed_extensions()
        self._render()

    def _render(self) -> None:
        while (c := self.curated_rows_box.get_first_child()) is not None:
            self.curated_rows_box.remove(c)
        while (c := self.installed_rows_box.get_first_child()) is not None:
            self.installed_rows_box.remove(c)

        curated_filtered = [
            sug
            for sug in extensions.CURATED_EXTENSIONS
            if (self._filter == "all" or sug.category == self._filter)
            and (
                not self._query
                or self._query in sug.name.lower()
                or self._query in sug.description.lower()
                or self._query in sug.category.lower()
            )
        ]

        if not curated_filtered:
            self.curated_rows_box.append(make_empty_card("No matching curated extensions"))
        else:
            for sug in curated_filtered:
                inst = self._installed.get(sug.uuid)
                row = self._build_curated_row(sug, inst)
                self.curated_rows_box.append(row)

        # All installed extensions
        inst_items = [
            ext
            for ext in sorted(self._installed.values(), key=lambda e: e.name.lower())
            if not self._query or self._query in ext.name.lower() or self._query in ext.uuid.lower()
        ]
        if not inst_items:
            msg = "No GNOME Shell extensions detected" if not self._installed else "No matching installed extensions"
            self.installed_rows_box.append(make_empty_card(msg))
        else:
            for idx, ext in enumerate(inst_items):
                self.installed_rows_box.append(self._build_installed_row(ext, first=(idx == 0)))

    def _build_curated_row(
        self,
        sug: extensions.SuggestedExtension,
        inst: extensions.InstalledExtension | None,
    ) -> Gtk.Box:
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        wrap.add_css_class("gtm-row-sep")

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        row.set_margin_top(13)
        row.set_margin_bottom(13)

        icon = Gtk.Image.new_from_icon_name(_EXT_ICONS.get(sug.uuid, "gtm-extensions-symbolic"))
        icon.set_pixel_size(22)
        icon.set_valign(Gtk.Align.CENTER)
        row.append(icon)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)

        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name_lbl = Gtk.Label(label=esc(sug.name))
        name_lbl.set_use_markup(True)
        name_lbl.set_xalign(0)
        name_lbl.add_css_class("gtm-card-title")
        title_row.append(name_lbl)
        title_row.append(make_badge(sug.category, active=False))
        info.append(title_row)

        desc_lbl = Gtk.Label(label=esc(sug.description))
        desc_lbl.set_use_markup(True)
        desc_lbl.set_xalign(0)
        desc_lbl.set_wrap(True)
        desc_lbl.add_css_class("gtm-card-sub")
        info.append(desc_lbl)
        row.append(info)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_valign(Gtk.Align.CENTER)

        if inst is not None:
            if inst.enabled:
                prefs_btn = Gtk.Button.new_from_icon_name("emblem-system-symbolic")
                prefs_btn.add_css_class("gtm-btn-icon")
                prefs_btn.set_tooltip_text("Extension Preferences")
                prefs_btn.connect("clicked", lambda _b, u=sug.uuid: self._open_prefs(u))
                controls.append(prefs_btn)

            sw = Gtk.Switch()
            sw.set_active(inst.enabled)
            sw.set_valign(Gtk.Align.CENTER)
            hid = sw.connect("notify::active", self._on_toggle, sug.uuid)
            sw._gtm_handler_id = hid
            controls.append(sw)
        else:
            install_btn = Gtk.Button(label="Install")
            install_btn.add_css_class("gtm-btn-secondary")
            install_btn.connect("clicked", self._on_install_ego, sug)
            controls.append(install_btn)

        web_btn = Gtk.Button.new_from_icon_name("external-link-symbolic")
        web_btn.add_css_class("flat")
        web_btn.add_css_class("gtm-btn-icon")
        web_btn.set_tooltip_text("Open on extensions.gnome.org")
        web_btn.connect("clicked", lambda _b, url=sug.ego_url: self._open_url(url))
        controls.append(web_btn)

        row.append(controls)
        wrap.append(row)
        return wrap

    def _build_installed_row(self, ext: extensions.InstalledExtension, first: bool) -> Gtk.Box:
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        if not first:
            wrap.add_css_class("gtm-row-sep")

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        row.set_margin_top(12)
        row.set_margin_bottom(12)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)

        t_lbl = Gtk.Label(label=esc(ext.name))
        t_lbl.set_use_markup(True)
        t_lbl.set_xalign(0)
        t_lbl.set_ellipsize(3)
        t_lbl.add_css_class("gtm-card-title")
        info.append(t_lbl)

        ver = f"v{ext.version} • " if ext.version else ""
        s_lbl = Gtk.Label(label=esc(f"{ver}{ext.uuid}"))
        s_lbl.set_use_markup(True)
        s_lbl.set_xalign(0)
        s_lbl.set_ellipsize(3)
        s_lbl.add_css_class("gtm-card-sub")
        info.append(s_lbl)
        row.append(info)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_valign(Gtk.Align.CENTER)

        if ext.enabled:
            prefs_btn = Gtk.Button.new_from_icon_name("emblem-system-symbolic")
            prefs_btn.add_css_class("gtm-btn-icon")
            prefs_btn.set_tooltip_text("Extension Preferences")
            prefs_btn.connect("clicked", lambda _b, u=ext.uuid: self._open_prefs(u))
            controls.append(prefs_btn)

        sw = Gtk.Switch()
        sw.set_active(ext.enabled)
        sw.set_valign(Gtk.Align.CENTER)
        hid = sw.connect("notify::active", self._on_toggle, ext.uuid)
        sw._gtm_handler_id = hid
        controls.append(sw)

        row.append(controls)
        wrap.append(row)
        return wrap

    def _on_toggle(self, sw: Gtk.Switch, _pspec, uuid: str) -> None:
        want = sw.get_active()
        try:
            extensions.set_extension_enabled(uuid, want)
            self.on_toast(f"{'Enabled' if want else 'Disabled'} {uuid}")
            self.refresh()
        except Exception as exc:
            hid = getattr(sw, "_gtm_handler_id", None)
            if hid is not None:
                sw.handler_block(hid)
            sw.set_active(not want)
            if hid is not None:
                sw.handler_unblock(hid)
            self.on_toast(f"Failed: {exc}")

    def _open_prefs(self, uuid: str) -> None:
        try:
            extensions.open_extension_prefs(uuid)
        except Exception as exc:
            self.on_toast(f"Could not open preferences: {exc}")

    def _on_install_ego(self, btn: Gtk.Button, sug: extensions.SuggestedExtension) -> None:
        btn.set_sensitive(False)
        btn.set_label("Installing...")
        self.on_toast(f"Downloading {sug.name} from extensions.gnome.org...")

        def worker():
            try:
                msg = extensions.install_extension_from_ego(sug.uuid)
                GLib.idle_add(self._finish_install, msg)
            except Exception as exc:
                GLib.idle_add(self._fail_install, btn, f"Install failed: {exc}")

        threading.Thread(target=worker, daemon=True).start()

    def _finish_install(self, msg: str) -> None:
        self.on_toast(msg)
        self.on_refresh_all()

    def _fail_install(self, btn: Gtk.Button, msg: str) -> None:
        btn.set_sensitive(True)
        btn.set_label("Install")
        self.on_toast(msg)

    def _open_url(self, url: str) -> None:
        Gio.AppInfo.launch_default_for_uri(url, None)
