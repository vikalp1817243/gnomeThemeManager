"""Desktop Theme Profiles page (save, switch, import, export, dual defaults)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk

from ...core import profiles
from ..utils import esc


class ProfilesPage(Gtk.ScrolledWindow):
    """Save and switch between full desktop theme presets and restore User/System defaults."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        get_parent_window: Callable[[], Gtk.Window],
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self.get_parent_window = get_parent_window
        self._rows: list[Gtk.Widget] = []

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

        # Dual Defaults group
        defaults_group = Adw.PreferencesGroup()
        defaults_group.set_title("Default Profiles")
        defaults_group.set_description("Switch between your pre-existing customized setup and stock Ubuntu.")
        root.append(defaults_group)

        self.user_def_row = Adw.ActionRow(title="User Default (Your Customized Setup)")
        ud_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ud_box.set_valign(Gtk.Align.CENTER)
        ud_update = Gtk.Button(label="Update")
        ud_update.connect("clicked", lambda *_: self._update_user_default())
        ud_box.append(ud_update)
        ud_apply = Gtk.Button(label="Restore")
        ud_apply.add_css_class("suggested-action")
        ud_apply.connect("clicked", lambda *_: self._restore_user_default())
        ud_box.append(ud_apply)
        self.user_def_row.add_suffix(ud_box)
        defaults_group.add(self.user_def_row)

        sys_row = Adw.ActionRow(title="System Default (Stock Ubuntu Yaru)")
        sys_row.set_subtitle("Yaru GTK, Yaru Icons &amp; Cursors, Ubuntu Sans fonts, default accent")
        sys_btn = Gtk.Button(label="Reset to Ubuntu")
        sys_btn.add_css_class("destructive-action")
        sys_btn.set_valign(Gtk.Align.CENTER)
        sys_btn.connect("clicked", lambda *_: self._confirm_reset_ubuntu())
        sys_row.add_suffix(sys_btn)
        defaults_group.add(sys_row)

        # Custom profile creation
        save_group = Adw.PreferencesGroup()
        save_group.set_title("Save Current Setup as New Profile")
        save_group.set_description(
            "Snapshots your active GTK theme, Shell theme, Libadwaita override, Icons, Cursors, Fonts, and Wallpaper."
        )
        root.append(save_group)

        self.name_row = Adw.EntryRow()
        self.name_row.set_title("Profile Name")
        save_btn = Gtk.Button(label="Save Snapshot")
        save_btn.add_css_class("suggested-action")
        save_btn.set_valign(Gtk.Align.CENTER)
        save_btn.connect("clicked", lambda *_: self._save_current())
        self.name_row.add_suffix(save_btn)
        save_group.add(self.name_row)

        import_btn = Gtk.Button(label="Import Profile (.json)")
        import_btn.set_halign(Gtk.Align.START)
        import_btn.connect("clicked", self._on_import)
        root.append(import_btn)

        self.list_group = Adw.PreferencesGroup(title="Saved Custom Profiles")
        root.append(self.list_group)

        if not defer_refresh:
            self.refresh()

    def refresh(self) -> None:
        ud = profiles.get_user_default_profile()
        if ud:
            self.user_def_row.set_subtitle(
                esc(f"GTK: {ud.gtk_theme or '-'} • Shell: {ud.shell_theme or '-'} • Icons: {ud.icon_theme or '-'}")
            )
        else:
            self.user_def_row.set_subtitle("Not saved yet — click Update to save your current look")

        for r in self._rows:
            self.list_group.remove(r)
        self._rows.clear()

        user_def_path = profiles.get_user_default_path().resolve()
        items = [(p, prof) for p, prof in profiles.list_profiles() if p.resolve() != user_def_path]
        if not items:
            empty = Adw.ActionRow(title="No custom profiles yet")
            empty.set_subtitle("Enter a profile name above and click Save Snapshot.")
            self.list_group.add(empty)
            self._rows.append(empty)
            return

        for path, prof in items:
            row = Adw.ActionRow()
            row.set_title(esc(prof.name))
            row.set_subtitle(
                esc(f"GTK: {prof.gtk_theme or '-'} • Shell: {prof.shell_theme or '-'} • Icons: {prof.icon_theme or '-'}")
            )

            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            box.set_valign(Gtk.Align.CENTER)

            apply_btn = Gtk.Button(label="Apply")
            apply_btn.add_css_class("suggested-action")
            apply_btn.connect("clicked", lambda _b, p=prof: self._apply(p))
            box.append(apply_btn)

            export_btn = Gtk.Button.new_from_icon_name("document-save-as-symbolic")
            export_btn.set_tooltip_text("Export profile JSON")
            export_btn.connect("clicked", lambda _b, fp=path: self._export(fp))
            box.append(export_btn)

            del_btn = Gtk.Button.new_from_icon_name("user-trash-symbolic")
            del_btn.add_css_class("destructive-action")
            del_btn.set_tooltip_text("Delete profile")
            del_btn.connect("clicked", lambda _b, fp=path, nm=prof.name: self._delete(fp, nm))
            box.append(del_btn)

            row.add_suffix(box)
            self.list_group.add(row)
            self._rows.append(row)

    def _update_user_default(self) -> None:
        profiles.ensure_user_default_profile(force=True)
        self.on_toast("Updated 'User Default' with your current look.")
        self.on_refresh_all()

    def _restore_user_default(self) -> None:
        try:
            notes = profiles.restore_user_default()
            self.on_toast(f"Restored User Default ({len(notes)} settings updated)")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Restore failed: {exc}")

    def _confirm_reset_ubuntu(self) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading("Reset to Stock Ubuntu (Yaru)?")
        dialog.set_body(
            "Switches GTK, Icons, Cursors, Fonts, Accent Color, and Wallpaper back to stock Ubuntu defaults "
            "and clears ~/.config/gtk-4.0.\n\nYour 'User Default' snapshot and installed themes remain untouched."
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("reset", "Reset to Ubuntu")
        dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._do_reset_ubuntu(r))
        dialog.present(self.get_parent_window())

    def _do_reset_ubuntu(self, response: str) -> None:
        if response != "reset":
            return
        try:
            profiles.reset_to_ubuntu_default()
            self.on_toast("Reset to stock Ubuntu (Yaru) system defaults.")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Reset failed: {exc}")

    def _save_current(self) -> None:
        name = self.name_row.get_text().strip()
        if not name:
            self.on_toast("Please enter a profile name.")
            return
        prof = profiles.capture_current_profile(name)
        profiles.save_profile(prof)
        self.name_row.set_text("")
        self.on_toast(f"Saved profile '{prof.name}'")
        self.refresh()

    def _apply(self, prof: profiles.ThemeProfile) -> None:
        try:
            notes = profiles.apply_profile(prof)
            self.on_toast(f"Applied '{prof.name}' ({len(notes)} settings updated)")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Failed to apply profile: {exc}")

    def _delete(self, path: Path, name: str) -> None:
        profiles.delete_profile(path)
        self.on_toast(f"Deleted profile '{name}'")
        self.refresh()

    def _on_import(self, _btn) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Import Profile JSON")
        dialog.open(self.get_parent_window(), None, self._on_import_picked)

    def _on_import_picked(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            gfile = dialog.open_finish(result)
            if gfile and gfile.get_path():
                prof = profiles.load_profile(Path(gfile.get_path()))
                profiles.save_profile(prof)
                self.on_toast(f"Imported profile '{prof.name}'")
                self.refresh()
        except Exception as exc:
            self.on_toast(f"Import failed: {exc}")

    def _export(self, src_path: Path) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Export Profile JSON")
        dialog.set_initial_name(src_path.name)
        dialog.save(self.get_parent_window(), None, lambda d, r: self._on_export_picked(d, r, src_path))

    def _on_export_picked(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult, src_path: Path) -> None:
        try:
            gfile = dialog.save_finish(result)
            if gfile and gfile.get_path():
                shutil.copy2(src_path, gfile.get_path())
                self.on_toast(f"Exported profile to {gfile.get_path()}")
        except Exception:
            pass
