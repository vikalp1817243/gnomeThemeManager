"""Dashboard & Quick Install Hub page."""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from ...core import extensions, gsettings, installer, profiles
from ...core.detector import AssetType, DetectedAsset, DetectionSession
from ..utils import esc


class DashboardPage(Gtk.ScrolledWindow):
    """Main landing page with drag-and-drop installer, Ubuntu Dock controls, and dual restore."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        get_parent_window: Callable[[], Gtk.Window],
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self.get_parent_window = get_parent_window
        self._is_installing = False
        self._pending_session: Optional[DetectionSession] = None
        self._ext_installing = False
        self.connect("destroy", lambda *_: self._clear_pending_session())

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(860)
        clamp.set_margin_top(24)
        clamp.set_margin_bottom(32)
        clamp.set_margin_start(18)
        clamp.set_margin_end(18)
        self.set_child(clamp)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        clamp.set_child(root)

        # ------------------------------------------------------------------
        # 1. Smart Upload / Drop / Path Install Card
        # ------------------------------------------------------------------
        install_group = Adw.PreferencesGroup()
        install_group.set_title("Install Themes, Icons, Fonts, or Wallpapers")
        install_group.set_description(
            "Drop or select any downloaded archive or folder. You will see a preview of what will change before it is applied."
        )
        root.append(install_group)

        drop_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        drop_frame.add_css_class("card")
        drop_frame.set_margin_top(6)
        drop_frame.set_margin_bottom(6)
        drop_frame.set_margin_start(2)
        drop_frame.set_margin_end(2)
        drop_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        drop_inner.set_margin_top(20)
        drop_inner.set_margin_bottom(20)
        drop_inner.set_margin_start(20)
        drop_inner.set_margin_end(20)
        drop_frame.append(drop_inner)

        drop_icon = Gtk.Image.new_from_icon_name("folder-download-symbolic")
        drop_icon.set_pixel_size(40)
        drop_icon.add_css_class("accent")
        drop_inner.append(drop_icon)

        drop_title = Gtk.Label(label="Drag & Drop a Theme Archive, Folder, Font, or Wallpaper")
        drop_title.add_css_class("title-4")
        drop_title.set_wrap(True)
        drop_inner.append(drop_title)

        drop_sub = Gtk.Label(label="Supports .zip, .tar.gz, .tar.xz, .tar.bz2, .tar.zst, .7z, .ttf, .otf, .png, .jpg")
        drop_sub.add_css_class("dim-label")
        drop_sub.set_wrap(True)
        drop_inner.append(drop_sub)

        path_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        path_box.set_margin_top(6)
        self.path_entry = Gtk.Entry()
        self.path_entry.set_hexpand(True)
        self.path_entry.set_placeholder_text("/home/user/Downloads/my-theme.tar.xz")
        self.path_entry.connect("activate", lambda *_: self._install_from_entry())
        path_box.append(self.path_entry)

        browse_file_btn = Gtk.Button(label="Browse File")
        browse_file_btn.connect("clicked", self._on_browse_file)
        path_box.append(browse_file_btn)

        browse_dir_btn = Gtk.Button(label="Browse Folder")
        browse_dir_btn.connect("clicked", self._on_browse_folder)
        path_box.append(browse_dir_btn)

        self.install_btn = Gtk.Button(label="Preview & Install")
        self.install_btn.add_css_class("suggested-action")
        self.install_btn.connect("clicked", lambda *_: self._install_from_entry())
        path_box.append(self.install_btn)

        drop_inner.append(path_box)

        drop_target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop_target.connect("drop", self._on_drop_files)
        drop_frame.add_controller(drop_target)

        install_group.add(drop_frame)

        self.auto_apply_row = Adw.SwitchRow()
        self.auto_apply_row.set_title("Apply Automatically After Install")
        self.auto_apply_row.set_subtitle("Turn off if you only want to add files to your library without switching now")
        self.auto_apply_row.set_active(True)
        install_group.add(self.auto_apply_row)

        self.system_wide_row = Adw.SwitchRow()
        self.system_wide_row.set_title("Install for All Users (/usr/share)")
        self.system_wide_row.set_subtitle("Off = your user folder only (~/.local/share). On = requires admin password")
        self.system_wide_row.set_active(False)
        install_group.add(self.system_wide_row)

        # ------------------------------------------------------------------
        # 2. Current Look & Dual Restore (User Default vs System Default)
        # ------------------------------------------------------------------
        appear_group = Adw.PreferencesGroup()
        appear_group.set_title("What Your Desktop Is Currently Using")
        appear_group.set_description("Each setting controls a specific part of Ubuntu")

        backup_btn = Gtk.Button(label="Save Profile")
        backup_btn.set_tooltip_text("Save current look as a backup profile")
        backup_btn.connect("clicked", self._on_quick_backup)
        appear_group.set_header_suffix(backup_btn)
        root.append(appear_group)

        self.scheme_row = Adw.ComboRow()
        self.scheme_row.set_title("Light / Dark Mode")
        self.scheme_row.set_subtitle("Tells apps and websites whether to use light or dark backgrounds")
        self._scheme_values = ["default", "prefer-dark", "prefer-light"]
        self.scheme_row.set_model(Gtk.StringList.new(["Default", "Prefer Dark", "Prefer Light"]))
        self._scheme_handler_id = self.scheme_row.connect("notify::selected", self._on_scheme_changed)
        appear_group.add(self.scheme_row)

        self.accent_row = Adw.ComboRow()
        self.accent_row.set_title("Accent Color")
        self.accent_row.set_subtitle("Highlight color for active buttons, toggles, and text selections")
        self._accent_values = ["blue", "teal", "green", "yellow", "orange", "red", "pink", "purple", "slate"]
        self.accent_row.set_model(Gtk.StringList.new([c.title() for c in self._accent_values]))
        self._accent_handler_id = self.accent_row.connect("notify::selected", self._on_accent_changed)
        appear_group.add(self.accent_row)

        self.active_gtk_row = Adw.ActionRow(title="App Windows Theme (GTK3)")
        self.active_shell_row = Adw.ActionRow(title="Top Bar, Dock &amp; Menus (GNOME Shell)")
        self.active_icon_row = Adw.ActionRow(title="Folders &amp; App Icons")
        self.active_cursor_row = Adw.ActionRow(title="Mouse Pointer (Cursor)")
        appear_group.add(self.active_gtk_row)
        appear_group.add(self.active_shell_row)
        appear_group.add(self.active_icon_row)
        appear_group.add(self.active_cursor_row)

        # Dual Restore group
        restore_group = Adw.PreferencesGroup()
        restore_group.set_title("Restore Defaults")
        restore_group.set_description(
            "Revert back to your own pre-existing customized look, or reset all the way to stock Ubuntu (Yaru)"
        )
        root.append(restore_group)

        self.user_default_row = Adw.ActionRow(title="User Default (Your Customized Look)")
        ud_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ud_btns.set_valign(Gtk.Align.CENTER)
        update_ud_btn = Gtk.Button(label="Update")
        update_ud_btn.set_tooltip_text("Overwrite User Default with your current desktop setup")
        update_ud_btn.connect("clicked", self._on_update_user_default)
        ud_btns.append(update_ud_btn)
        restore_ud_btn = Gtk.Button(label="Restore")
        restore_ud_btn.add_css_class("suggested-action")
        restore_ud_btn.connect("clicked", self._on_restore_user_default)
        ud_btns.append(restore_ud_btn)
        self.user_default_row.add_suffix(ud_btns)
        restore_group.add(self.user_default_row)

        sys_default_row = Adw.ActionRow(title="System Default (Stock Ubuntu Yaru)")
        sys_default_row.set_subtitle("Restores Yaru GTK, Yaru Icons/Cursors, Ubuntu Sans fonts, and clears GTK4 overrides")
        reset_sys_btn = Gtk.Button(label="Reset to Ubuntu")
        reset_sys_btn.add_css_class("destructive-action")
        reset_sys_btn.set_valign(Gtk.Align.CENTER)
        reset_sys_btn.connect("clicked", self._on_confirm_reset_ubuntu)
        sys_default_row.add_suffix(reset_sys_btn)
        restore_group.add(sys_default_row)

        # ------------------------------------------------------------------
        # 3. Ubuntu Dock Controls (when dash-to-dock schema is present)
        # ------------------------------------------------------------------
        self.dock_group = Adw.PreferencesGroup()
        self.dock_group.set_title("Ubuntu Dock")
        self.dock_group.set_description("Quick customization for the Ubuntu Dock panel")
        root.append(self.dock_group)

        if gsettings.is_ubuntu_dock_available():
            self.dock_pos_row = Adw.ComboRow(title="Dock Position on Screen")
            self._dock_positions = ["LEFT", "BOTTOM", "RIGHT", "TOP"]
            self.dock_pos_row.set_model(Gtk.StringList.new(["Left", "Bottom", "Right", "Top"]))
            self._dock_pos_hid = self.dock_pos_row.connect("notify::selected", self._on_dock_pos_changed)
            self.dock_group.add(self.dock_pos_row)

            self.dock_panel_row = Adw.SwitchRow(
                title="Full-Length Panel Mode",
                subtitle="Off = compact floating dock; On = stretches edge-to-edge",
            )
            self._dock_panel_hid = self.dock_panel_row.connect("notify::active", self._on_dock_panel_changed)
            self.dock_group.add(self.dock_panel_row)

            self.dock_hide_row = Adw.SwitchRow(
                title="Auto-Hide Dock",
                subtitle="Hide the dock automatically when a window overlaps it",
            )
            self._dock_hide_hid = self.dock_hide_row.connect("notify::active", self._on_dock_hide_changed)
            self.dock_group.add(self.dock_hide_row)

            self.dock_size_row = Adw.SpinRow.new_with_range(20, 64, 4)
            self.dock_size_row.set_title("Dock Icon Size (px)")
            self._dock_size_hid = self.dock_size_row.connect("notify::value", self._on_dock_size_changed)
            self.dock_group.add(self.dock_size_row)
        else:
            self.dock_group.set_visible(False)

        # ------------------------------------------------------------------
        # 4. Advanced Desktop Compatibility
        # ------------------------------------------------------------------
        enhance_group = Adw.PreferencesGroup()
        enhance_group.set_title("Advanced Desktop Compatibility")
        enhance_group.set_description("Optional fixes if modern Ubuntu apps, Snaps, or Flatpaks don't match your theme")
        root.append(enhance_group)

        self.gtk4_row = Adw.ActionRow()
        self.gtk4_row.set_title("Modern Apps Override (GTK4 / Libadwaita)")
        self.gtk4_clear_btn = Gtk.Button(label="Reset to Default")
        self.gtk4_clear_btn.set_valign(Gtk.Align.CENTER)
        self.gtk4_clear_btn.connect("clicked", self._on_clear_gtk4)
        self.gtk4_row.add_suffix(self.gtk4_clear_btn)
        enhance_group.add(self.gtk4_row)

        self.flatpak_row = Adw.SwitchRow()
        self.flatpak_row.set_title("Allow Flatpak Apps to Use Custom Themes")
        self.flatpak_row.set_subtitle("Grants Flatpak apps read-only access to ~/.local/share/themes and icons")
        self._flatpak_handler_id = self.flatpak_row.connect("notify::active", self._on_flatpak_toggled)
        enhance_group.add(self.flatpak_row)

        legacy_row = Adw.ActionRow()
        legacy_row.set_title("Legacy &amp; Snap App Symlinks (~/.themes &amp; ~/.icons)")
        legacy_row.set_subtitle("Links ~/.local/share themes and icons into ~/.themes and ~/.icons for older apps")
        legacy_btn = Gtk.Button(label="Sync Now")
        legacy_btn.set_valign(Gtk.Align.CENTER)
        legacy_btn.connect("clicked", self._on_sync_legacy)
        legacy_row.add_suffix(legacy_btn)
        enhance_group.add(legacy_row)

        self.user_theme_ext_row = Adw.ActionRow()
        self.user_theme_ext_row.set_title("User Themes Extension (for Top Bar / Shell)")
        self.user_theme_ext_btn = Gtk.Button(label="Enable")
        self.user_theme_ext_btn.set_valign(Gtk.Align.CENTER)
        self.user_theme_ext_btn.connect("clicked", self._on_fix_user_theme_ext)
        self.user_theme_ext_row.add_suffix(self.user_theme_ext_btn)
        enhance_group.add(self.user_theme_ext_row)

        # ------------------------------------------------------------------
        # 5. Where to Get Themes, Icons, Cursors & Fonts
        # ------------------------------------------------------------------
        sources_group = Adw.PreferencesGroup()
        sources_group.set_title("Where to Download Themes, Icons, Cursors &amp; Fonts")
        sources_group.set_description("Download any archive from these sites, then drop it above to install")
        root.append(sources_group)

        sources = [
            ("GNOME-Look.org", "GTK themes, GNOME Shell themes, Icon packs, Cursors, and Wallpapers", "https://www.gnome-look.org"),
            ("Pling / OpenDesktop", "Community-curated Linux themes, icons, and desktop packs", "https://www.pling.com"),
            ("Google Fonts", "Free open-source .ttf/.otf font families", "https://fonts.google.com"),
            ("Nerd Fonts", "Developer &amp; terminal fonts with patched icons", "https://www.nerdfonts.com/font-downloads"),
            ("GNOME Extensions", "Browse all official GNOME Shell extensions", "https://extensions.gnome.org"),
        ]
        for title, desc, url in sources:
            srow = Adw.ActionRow(title=title)
            srow.set_subtitle(desc)
            open_btn = Gtk.Button.new_from_icon_name("external-link-symbolic")
            open_btn.set_tooltip_text(f"Open {url}")
            open_btn.set_valign(Gtk.Align.CENTER)
            open_btn.connect("clicked", lambda _b, u=url: Gio.AppInfo.launch_default_for_uri(u, None))
            srow.add_suffix(open_btn)
            sources_group.add(srow)

        self.refresh()

    def refresh(self) -> None:
        scheme = gsettings.get_color_scheme()
        idx = self._scheme_values.index(scheme) if scheme in self._scheme_values else 0
        self.scheme_row.handler_block(self._scheme_handler_id)
        self.scheme_row.set_selected(idx)
        self.scheme_row.handler_unblock(self._scheme_handler_id)

        accent = gsettings.get_accent_color()
        aidx = self._accent_values.index(accent) if accent in self._accent_values else 0
        self.accent_row.handler_block(self._accent_handler_id)
        self.accent_row.set_selected(aidx)
        self.accent_row.handler_unblock(self._accent_handler_id)

        self.active_gtk_row.set_subtitle(
            esc(f"Current: {gsettings.get_gtk_theme() or 'Not set'} — Styles classic GTK3 windows, buttons, and menus")
        )
        self.active_shell_row.set_subtitle(
            esc(f"Current: {gsettings.get_shell_theme() or 'Default'} — Styles the Ubuntu top bar, calendar, and overview")
        )
        self.active_icon_row.set_subtitle(
            esc(f"Current: {gsettings.get_icon_theme() or 'Not set'} — Styles folder, file, and application icons")
        )
        self.active_cursor_row.set_subtitle(
            esc(f"Current: {gsettings.get_cursor_theme() or 'Default'} ({gsettings.get_cursor_size()}px) — Styles your mouse pointer")
        )

        # User Default summary
        ud = profiles.get_user_default_profile()
        if ud:
            self.user_default_row.set_subtitle(
                esc(f"Saved: GTK '{ud.gtk_theme or '-'}', Shell '{ud.shell_theme or '-'}', Icons '{ud.icon_theme or '-'}'")
            )
        else:
            self.user_default_row.set_subtitle("Not saved yet — click Update to save your current customized look")

        # Ubuntu Dock
        if gsettings.is_ubuntu_dock_available():
            pos = gsettings.get_dock_position()
            pidx = self._dock_positions.index(pos) if pos in self._dock_positions else 0
            self.dock_pos_row.handler_block(self._dock_pos_hid)
            self.dock_pos_row.set_selected(pidx)
            self.dock_pos_row.handler_unblock(self._dock_pos_hid)

            self.dock_panel_row.handler_block(self._dock_panel_hid)
            self.dock_panel_row.set_active(gsettings.get_dock_panel_mode())
            self.dock_panel_row.handler_unblock(self._dock_panel_hid)

            self.dock_hide_row.handler_block(self._dock_hide_hid)
            self.dock_hide_row.set_active(gsettings.get_dock_autohide())
            self.dock_hide_row.handler_unblock(self._dock_hide_hid)

            self.dock_size_row.handler_block(self._dock_size_hid)
            self.dock_size_row.set_value(gsettings.get_dock_icon_size())
            self.dock_size_row.handler_unblock(self._dock_size_hid)

        gtk4_theme = installer.get_gtk4_override_theme()
        if gtk4_theme:
            self.gtk4_row.set_subtitle(
                esc(f"Active: {gtk4_theme} — Modern apps (Files, Settings) use this theme via ~/.config/gtk-4.0")
            )
            self.gtk4_clear_btn.set_sensitive(True)
        else:
            self.gtk4_row.set_subtitle(
                "Default Libadwaita look — Modern apps (Files, Settings) use Ubuntu's built-in style"
            )
            self.gtk4_clear_btn.set_sensitive(False)

        if installer.is_flatpak_available():
            self.flatpak_row.set_sensitive(True)
            self.flatpak_row.handler_block(self._flatpak_handler_id)
            self.flatpak_row.set_active(installer.is_flatpak_theming_enabled())
            self.flatpak_row.handler_unblock(self._flatpak_handler_id)
        else:
            self.flatpak_row.set_sensitive(False)
            self.flatpak_row.set_subtitle("Flatpak is not installed")

        installed = extensions.list_installed_extensions()
        ut_uuid = "user-theme@gnome-shell-extensions.gcampax.github.com"
        if ut_uuid in installed:
            ext = installed[ut_uuid]
            if ext.enabled:
                self.user_theme_ext_row.set_subtitle("Installed &amp; Enabled — Custom Top Bar / Shell themes are ready")
                self.user_theme_ext_btn.set_visible(False)
            else:
                self.user_theme_ext_row.set_subtitle("Installed but disabled — Enable to allow custom Top Bar / Shell themes")
                self.user_theme_ext_btn.set_label("Enable")
                self.user_theme_ext_btn.set_visible(True)
        else:
            self.user_theme_ext_row.set_subtitle("Not installed — Required if you want to change the Top Bar / Shell theme")
            self.user_theme_ext_btn.set_label("Install")
            self.user_theme_ext_btn.set_visible(True)

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    def _set_busy(self, busy: bool) -> None:
        self._is_installing = busy
        self.install_btn.set_sensitive(not busy)
        self.install_btn.set_label("Working..." if busy else "Preview & Install")

    def _on_quick_backup(self, _btn) -> None:
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        name = f"Backup {stamp}"
        prof = profiles.capture_current_profile(name)
        profiles.save_profile(prof)
        self.on_toast(f"Saved '{name}' in the Profiles tab!")
        self.on_refresh_all()

    def _on_update_user_default(self, _btn) -> None:
        profiles.ensure_user_default_profile(force=True)
        self.on_toast("Updated 'User Default' with your current look.")
        self.on_refresh_all()

    def _on_restore_user_default(self, _btn) -> None:
        try:
            notes = profiles.restore_user_default()
            self.on_toast(f"Restored User Default ({len(notes)} settings updated)")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Restore failed: {exc}")

    def _on_confirm_reset_ubuntu(self, _btn) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading("Reset to Stock Ubuntu (Yaru)?")
        dialog.set_body(
            "This switches your GTK theme, Icons, Cursors, Fonts, Accent Color, and Wallpaper back to stock Ubuntu defaults "
            "and clears ~/.config/gtk-4.0.\n\nYour 'User Default' snapshot and installed themes will remain untouched."
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("reset", "Reset to Ubuntu")
        dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", self._on_reset_ubuntu_response)
        dialog.present(self.get_parent_window())

    def _on_reset_ubuntu_response(self, _dialog, response: str) -> None:
        if response != "reset":
            return
        try:
            profiles.reset_to_ubuntu_default()
            self.on_toast("Reset to stock Ubuntu (Yaru) system defaults.")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Reset failed: {exc}")

    def _on_dock_pos_changed(self, row: Adw.ComboRow, _pspec) -> None:
        idx = row.get_selected()
        if 0 <= idx < len(self._dock_positions):
            try:
                gsettings.set_dock_position(self._dock_positions[idx])
                self.on_toast(f"Dock position set to {self._dock_positions[idx].title()}")
            except Exception as exc:
                self.on_toast(f"Dock error: {exc}")

    def _on_dock_panel_changed(self, row: Adw.SwitchRow, _pspec) -> None:
        try:
            gsettings.set_dock_panel_mode(row.get_active())
        except Exception as exc:
            self.on_toast(f"Dock error: {exc}")

    def _on_dock_hide_changed(self, row: Adw.SwitchRow, _pspec) -> None:
        try:
            gsettings.set_dock_autohide(row.get_active())
        except Exception as exc:
            self.on_toast(f"Dock error: {exc}")

    def _on_dock_size_changed(self, row: Adw.SpinRow, _pspec) -> None:
        try:
            gsettings.set_dock_icon_size(int(row.get_value()))
        except Exception as exc:
            self.on_toast(f"Dock error: {exc}")

    def _on_sync_legacy(self, _btn) -> None:
        try:
            t_count, i_count = installer.sync_legacy_symlinks()
            self.on_toast(f"Synced {t_count} theme link(s) and {i_count} icon link(s) to ~/.themes and ~/.icons.")
        except Exception as exc:
            self.on_toast(f"Sync failed: {exc}")

    def _on_drop_files(self, _target, value, _x, _y) -> bool:
        if self._is_installing:
            self.on_toast("An installation is already in progress.")
            return False
        if isinstance(value, Gdk.FileList):
            files = value.get_files()
            if files:
                path = files[0].get_path()
                if path:
                    self.path_entry.set_text(path)
                    self._preview_and_confirm(Path(path))
                    return True
        return False

    def _on_browse_file(self, _btn) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Theme Archive, Font, or Wallpaper")
        dialog.open(self.get_parent_window(), None, self._on_file_picked)

    def _on_file_picked(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            gfile = dialog.open_finish(result)
            if gfile and gfile.get_path():
                self.path_entry.set_text(gfile.get_path())
        except Exception:
            pass

    def _on_browse_folder(self, _btn) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Theme, Icon, Cursor, or Font Folder")
        dialog.select_folder(self.get_parent_window(), None, self._on_folder_picked)

    def _on_folder_picked(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            gfile = dialog.select_folder_finish(result)
            if gfile and gfile.get_path():
                self.path_entry.set_text(gfile.get_path())
        except Exception:
            pass

    def _install_from_entry(self) -> None:
        if self._is_installing:
            self.on_toast("Please wait for the current operation to finish.")
            return
        raw = self.path_entry.get_text().strip()
        if not raw:
            self.on_toast("Please enter or browse a file/folder path first.")
            return
        self._preview_and_confirm(Path(raw))

    def _describe_effect(self, asset: DetectedAsset, auto_apply: bool, system_wide: bool) -> str:
        loc = "/usr/share" if system_wide else "~/.local/share"
        if asset.asset_type == AssetType.GTK_THEME:
            parts = []
            if asset.has_gtk3:
                parts.append("Classic App Windows (GTK3)")
            if asset.has_gtk4:
                parts.append("Modern Apps (GTK4/Libadwaita)")
            if asset.has_shell:
                parts.append("Top Bar & Dock (GNOME Shell)")
            effect = ", ".join(parts) if parts else "App Windows"
            action = f"Install to {loc}/themes/{asset.name}"
            if auto_apply:
                action += f"\n   Will change: {effect}"
            return f"• Theme '{asset.name}'\n   {action}"

        if asset.asset_type == AssetType.ICON_THEME:
            action = f"Install to {loc}/icons/{asset.name}"
            if auto_apply:
                action += "\n   Will change: Folders & App Icons" + (" + Mouse Pointer" if asset.has_cursors else "")
            return f"• Icon Pack '{asset.name}'\n   {action}"

        if asset.asset_type == AssetType.CURSOR_THEME:
            action = f"Install to {loc}/icons/{asset.name}"
            if auto_apply:
                action += "\n   Will change: Mouse Pointer"
            return f"• Cursor Pack '{asset.name}'\n   {action}"

        if asset.asset_type == AssetType.FONT:
            return f"• Font '{asset.name}' ({asset.details})\n   Install to {loc}/fonts & refresh font cache"

        if asset.asset_type == AssetType.WALLPAPER:
            action = "Copy to ~/.local/share/backgrounds"
            if auto_apply:
                action += "\n   Will change: Desktop Wallpaper (Light & Dark)"
            return f"• Wallpaper '{asset.name}'\n   {action}"

        return f"• {asset.name}"

    def _clear_pending_session(self) -> None:
        if self._pending_session is not None:
            self._pending_session.cleanup()
            self._pending_session = None

    def _preview_and_confirm(self, path: Path) -> None:
        self._clear_pending_session()
        self._set_busy(True)
        auto_apply = self.auto_apply_row.get_active()
        system_wide = self.system_wide_row.get_active()
        self.on_toast(f"Inspecting {path.name}...")

        def inspect_worker():
            session = DetectionSession(path)
            try:
                session.detect()
                if not session.assets:
                    session.cleanup()
                    GLib.idle_add(self._abort_busy, "No supported themes, icons, cursors, fonts, or wallpapers found.")
                    return
                lines = [self._describe_effect(a, auto_apply, system_wide) for a in session.assets]
                body = "\n\n".join(lines)
                GLib.idle_add(self._show_confirm_dialog, path, session, body, auto_apply, system_wide)
            except Exception as exc:
                session.cleanup()
                GLib.idle_add(self._abort_busy, f"Could not inspect path: {exc}")

        threading.Thread(target=inspect_worker, daemon=True).start()

    def _abort_busy(self, message: str) -> None:
        self._clear_pending_session()
        self._set_busy(False)
        self.on_toast(message)

    def _show_confirm_dialog(
        self,
        path: Path,
        session: DetectionSession,
        body: str,
        auto_apply: bool,
        system_wide: bool,
    ) -> None:
        self._pending_session = session
        dialog = Adw.AlertDialog()
        dialog.set_heading(f"Ready to Install {len(session.assets)} Item(s)")
        dialog.set_body(body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("install", "Install & Apply" if auto_apply else "Install Only")
        dialog.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("install")
        dialog.set_close_response("cancel")
        dialog.connect(
            "response",
            lambda _d, resp: self._on_confirm_response(resp, path, session, auto_apply, system_wide),
        )
        dialog.present(self.get_parent_window())

    def _on_confirm_response(
        self,
        response: str,
        path: Path,
        session: DetectionSession,
        auto_apply: bool,
        system_wide: bool,
    ) -> None:
        if response != "install":
            self._clear_pending_session()
            self._set_busy(False)
            self.on_toast("Installation cancelled.")
            return
        self._run_install(path, session, auto_apply, system_wide)

    def _run_install(
        self,
        path: Path,
        session: DetectionSession,
        auto_apply: bool,
        system_wide: bool,
    ) -> None:
        self.on_toast(f"Installing from {path.name}...")

        def worker():
            try:
                if not session.assets:
                    GLib.idle_add(self._abort_busy, "Nothing to install.")
                    return

                failures: list[str] = []
                for asset in session.assets:
                    res = installer.install_detected_asset(asset, system_wide=system_wide)
                    if not res.success:
                        failures.append(f"{asset.name}: {res.message}")
                        continue

                    if auto_apply:
                        try:
                            if asset.asset_type == AssetType.GTK_THEME:
                                gsettings.set_gtk_theme(asset.name)
                                if asset.has_gtk4:
                                    installer.apply_gtk4_override(res.dest_path)
                                if asset.has_shell and gsettings.is_user_theme_schema_available():
                                    gsettings.set_shell_theme(asset.name)
                            elif asset.asset_type == AssetType.ICON_THEME:
                                gsettings.set_icon_theme(asset.name)
                                if asset.has_cursors:
                                    gsettings.set_cursor_theme(asset.name)
                            elif asset.asset_type == AssetType.CURSOR_THEME:
                                gsettings.set_cursor_theme(asset.name)
                            elif asset.asset_type == AssetType.WALLPAPER:
                                gsettings.set_wallpaper(res.dest_path, both=True)
                        except Exception:
                            pass

                if failures:
                    summary = f"Completed with errors: {'; '.join(failures)}"
                else:
                    summary = f"Installed {len(session.assets)} item(s)." + (" Applied!" if auto_apply else "")
                GLib.idle_add(self._finish_install, summary)
            except Exception as exc:
                GLib.idle_add(self._abort_busy, f"Install error: {exc}")
            finally:
                session.cleanup()
                if self._pending_session is session:
                    self._pending_session = None

        threading.Thread(target=worker, daemon=True).start()

    def _finish_install(self, summary: str) -> None:
        self._clear_pending_session()
        self._set_busy(False)
        self.on_toast(summary)
        self.on_refresh_all()

    def _on_scheme_changed(self, row: Adw.ComboRow, _pspec) -> None:
        idx = row.get_selected()
        if 0 <= idx < len(self._scheme_values):
            try:
                gsettings.set_color_scheme(self._scheme_values[idx])
                self.on_toast(f"Light / Dark mode set to {self._scheme_values[idx]}")
            except Exception as exc:
                self.on_toast(f"Error: {exc}")

    def _on_accent_changed(self, row: Adw.ComboRow, _pspec) -> None:
        idx = row.get_selected()
        if 0 <= idx < len(self._accent_values):
            try:
                gsettings.set_accent_color(self._accent_values[idx])
                self.on_toast(f"Accent color set to {self._accent_values[idx]}")
            except Exception as exc:
                self.on_toast(f"Accent color not supported or failed: {exc}")

    def _on_clear_gtk4(self, _btn) -> None:
        msg = installer.clear_gtk4_override()
        self.on_toast(msg)
        self.refresh()

    def _on_flatpak_toggled(self, row: Adw.SwitchRow, _pspec) -> None:
        want = row.get_active()
        try:
            if want:
                msg = installer.enable_flatpak_theming()
            else:
                msg = installer.disable_flatpak_theming()
            self.on_toast(msg)
        except Exception as exc:
            self.flatpak_row.handler_block(self._flatpak_handler_id)
            self.flatpak_row.set_active(not want)
            self.flatpak_row.handler_unblock(self._flatpak_handler_id)
            self.on_toast(f"Flatpak error: {exc}")

    def _on_fix_user_theme_ext(self, _btn) -> None:
        if self._ext_installing:
            return
        ut_uuid = "user-theme@gnome-shell-extensions.gcampax.github.com"
        installed = extensions.list_installed_extensions()
        if ut_uuid in installed:
            try:
                extensions.set_extension_enabled(ut_uuid, True)
                self.on_toast("Enabled User Themes extension.")
                self.on_refresh_all()
            except Exception as exc:
                self.on_toast(f"Failed to enable: {exc}")
        else:
            self._ext_installing = True
            self.user_theme_ext_btn.set_sensitive(False)
            self.user_theme_ext_btn.set_label("Installing...")
            self.on_toast("Installing User Themes from extensions.gnome.org...")

            def worker():
                try:
                    msg = extensions.install_extension_from_ego(ut_uuid)
                    GLib.idle_add(self._finish_ext_install, msg, True)
                except Exception as exc:
                    GLib.idle_add(self._finish_ext_install, f"Install failed: {exc}", False)

            threading.Thread(target=worker, daemon=True).start()

    def _finish_ext_install(self, msg: str, success: bool) -> None:
        self._ext_installing = False
        self.user_theme_ext_btn.set_sensitive(True)
        if not success:
            self.user_theme_ext_btn.set_label("Install")
        self.on_toast(msg)
        if success:
            self.on_refresh_all()
