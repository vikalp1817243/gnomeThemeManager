"""GNOME Extensions suggestions and management page."""

from __future__ import annotations

import threading
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk

from ...core import extensions
from ..utils import esc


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
        self._suggested_rows: list[Gtk.Widget] = []
        self._installed_rows: list[Gtk.Widget] = []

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

        self.suggested_group = Adw.PreferencesGroup()
        self.suggested_group.set_title("Recommended Extensions for Ubuntu Theming")
        self.suggested_group.set_description(
            "Install or toggle popular extensions to unlock GNOME Shell themes, blur, docks, and animations."
        )
        root.append(self.suggested_group)

        self.installed_group = Adw.PreferencesGroup()
        self.installed_group.set_title("All Installed Extensions")
        root.append(self.installed_group)

        if not defer_refresh:
            self.refresh()

    def refresh(self) -> None:
        for r in self._suggested_rows:
            self.suggested_group.remove(r)
        self._suggested_rows.clear()

        for r in self._installed_rows:
            self.installed_group.remove(r)
        self._installed_rows.clear()

        installed = extensions.list_installed_extensions()

        # Suggested extensions
        for sug in extensions.CURATED_EXTENSIONS:
            inst = installed.get(sug.uuid)
            row = Adw.ActionRow()
            row.set_title(f"{esc(sug.name)}  [{esc(sug.category)}]")
            row.set_subtitle(esc(sug.description))

            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            box.set_valign(Gtk.Align.CENTER)

            if inst is not None:
                if inst.enabled:
                    prefs_btn = Gtk.Button.new_from_icon_name("emblem-system-symbolic")
                    prefs_btn.set_tooltip_text("Extension Preferences")
                    prefs_btn.connect("clicked", lambda _b, u=sug.uuid: self._open_prefs(u))
                    box.append(prefs_btn)

                sw = Gtk.Switch()
                sw.set_active(inst.enabled)
                sw.set_valign(Gtk.Align.CENTER)
                hid = sw.connect("notify::active", self._on_toggle, sug.uuid)
                sw._gtm_handler_id = hid
                box.append(sw)
            else:
                install_btn = Gtk.Button(label="Install")
                install_btn.add_css_class("suggested-action")
                install_btn.connect("clicked", self._on_install_ego, sug)
                box.append(install_btn)

            web_btn = Gtk.Button.new_from_icon_name("external-link-symbolic")
            web_btn.set_tooltip_text("Open on extensions.gnome.org")
            web_btn.connect("clicked", lambda _b, url=sug.ego_url: self._open_url(url))
            box.append(web_btn)

            row.add_suffix(box)
            self.suggested_group.add(row)
            self._suggested_rows.append(row)

        # All installed extensions
        if not installed:
            empty = Adw.ActionRow(title="No GNOME Shell extensions detected")
            empty.set_subtitle("Make sure gnome-extensions CLI is available.")
            self.installed_group.add(empty)
            self._installed_rows.append(empty)
        else:
            for ext in sorted(installed.values(), key=lambda e: e.name.lower()):
                row = Adw.ActionRow()
                row.set_title(esc(ext.name))
                ver = f"v{ext.version} • " if ext.version else ""
                row.set_subtitle(esc(f"{ver}{ext.uuid}"))

                box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                box.set_valign(Gtk.Align.CENTER)

                if ext.enabled:
                    prefs_btn = Gtk.Button.new_from_icon_name("emblem-system-symbolic")
                    prefs_btn.set_tooltip_text("Extension Preferences")
                    prefs_btn.connect("clicked", lambda _b, u=ext.uuid: self._open_prefs(u))
                    box.append(prefs_btn)

                sw = Gtk.Switch()
                sw.set_active(ext.enabled)
                sw.set_valign(Gtk.Align.CENTER)
                hid = sw.connect("notify::active", self._on_toggle, ext.uuid)
                sw._gtm_handler_id = hid
                box.append(sw)

                row.add_suffix(box)
                self.installed_group.add(row)
                self._installed_rows.append(row)

    def _on_toggle(self, sw: Gtk.Switch, _pspec, uuid: str) -> None:
        want = sw.get_active()
        try:
            extensions.set_extension_enabled(uuid, want)
            state = "Enabled" if want else "Disabled"
            self.on_toast(f"{state} {uuid}")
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
