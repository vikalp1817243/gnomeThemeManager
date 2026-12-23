"""Profiles & Snapshots page with App Appearance switcher (Obsidian / Dark / Light / System)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk

from ...core import app_config, profiles
from ..utils import esc
from ..widgets import make_badge, make_empty_card, make_page_header, make_section_header

_APPEARANCE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("obsidian", "Obsidian"),
    ("dark", "Dark"),
    ("light", "Light"),
    ("system", "System"),
)


class ProfilesPage(Gtk.ScrolledWindow):
    """Backup, restore, switch profiles, and pick the app's own appearance theme."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        get_parent_window: Callable[[], Gtk.Window],
        on_theme_changed: Optional[Callable[[str], None]] = None,
        defer_refresh: bool = False,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self.get_parent_window = get_parent_window
        self.on_theme_changed = on_theme_changed
        self._theme_buttons: dict[str, Gtk.Button] = {}

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(1020)
        clamp.set_margin_top(26)
        clamp.set_margin_bottom(36)
        clamp.set_margin_start(28)
        clamp.set_margin_end(28)
        self.set_child(clamp)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        clamp.set_child(root)

        # Header with + Save Snapshot & Import (.json)
        hdr_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        save_snap_btn = Gtk.Button(label="+ Save Snapshot")
        save_snap_btn.add_css_class("gtm-btn-primary")
        save_snap_btn.connect("clicked", lambda *_: self.open_save_snapshot_dialog())
        hdr_btns.append(save_snap_btn)

        import_btn = Gtk.Button()
        import_btn.add_css_class("gtm-btn-secondary")
        imp_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        imp_inner.append(Gtk.Image.new_from_icon_name("document-save-as-symbolic"))
        imp_inner.append(Gtk.Label(label="Import (.json)"))
        import_btn.set_child(imp_inner)
        import_btn.connect("clicked", self._on_import)
        hdr_btns.append(import_btn)

        root.append(
            make_page_header(
                "Profiles & Snapshots",
                "Backup, restore, and switch between desktop configuration profiles",
                right_widget=hdr_btns,
            )
        )

        # ------------------------------------------------------------------
        # Default Profiles
        # ------------------------------------------------------------------
        def_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        def_sec.append(make_section_header("Default Profiles"))

        # User Default card
        ud_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        ud_card.add_css_class("gtm-card")
        ud_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ud_info.set_hexpand(True)
        ud_info.set_valign(Gtk.Align.CENTER)
        ud_title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ud_t = Gtk.Label(label="User Default")
        ud_t.add_css_class("gtm-section-title")
        ud_title_row.append(ud_t)
        ud_title_row.append(make_badge("Your Customized Setup", active=False))
        ud_info.append(ud_title_row)
        self.user_def_sub = Gtk.Label(label="Not saved yet")
        self.user_def_sub.set_xalign(0)
        self.user_def_sub.set_wrap(True)
        self.user_def_sub.add_css_class("gtm-card-sub")
        ud_info.append(self.user_def_sub)
        ud_card.append(ud_info)

        ud_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ud_btns.set_valign(Gtk.Align.CENTER)
        ud_update = Gtk.Button(label="Update")
        ud_update.add_css_class("gtm-btn-secondary")
        ud_update.connect("clicked", lambda *_: self._update_user_default())
        ud_btns.append(ud_update)
        ud_restore = Gtk.Button(label="Restore")
        ud_restore.add_css_class("gtm-btn-primary")
        ud_restore.connect("clicked", lambda *_: self._restore_user_default())
        ud_btns.append(ud_restore)
        ud_card.append(ud_btns)
        def_sec.append(ud_card)

        # System Default card
        sys_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        sys_card.add_css_class("gtm-card")
        sys_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sys_info.set_hexpand(True)
        sys_info.set_valign(Gtk.Align.CENTER)
        sys_title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        sys_t = Gtk.Label(label="System Default")
        sys_t.add_css_class("gtm-section-title")
        sys_title_row.append(sys_t)
        sys_title_row.append(make_badge("Stock Ubuntu Yaru", active=False))
        sys_info.append(sys_title_row)
        sys_sub = Gtk.Label(label="Yaru GTK, Yaru Icons & Cursors, Ubuntu Sans fonts, default accent")
        sys_sub.set_xalign(0)
        sys_sub.set_wrap(True)
        sys_sub.add_css_class("gtm-card-sub")
        sys_info.append(sys_sub)
        sys_card.append(sys_info)

        reset_btn = Gtk.Button(label="Reset to Ubuntu")
        reset_btn.add_css_class("gtm-btn-secondary")
        reset_btn.add_css_class("gtm-btn-danger-hover")
        reset_btn.set_valign(Gtk.Align.CENTER)
        reset_btn.connect("clicked", lambda *_: self._confirm_reset_ubuntu())
        sys_card.append(reset_btn)
        def_sec.append(sys_card)
        root.append(def_sec)

        # ------------------------------------------------------------------
        # Saved Custom Profiles
        # ------------------------------------------------------------------
        custom_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.custom_count_lbl = Gtk.Label(label="0 saved profiles")
        self.custom_count_lbl.set_xalign(0)
        self.custom_count_lbl.add_css_class("gtm-section-meta")

        open_prof_btn = Gtk.Button()
        open_prof_btn.add_css_class("flat")
        op_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        op_box.append(Gtk.Image.new_from_icon_name("folder-symbolic"))
        op_box.append(Gtk.Label(label="Open Folder"))
        open_prof_btn.set_child(op_box)
        open_prof_btn.set_tooltip_text(f"Open {profiles.PROFILES_DIR}")
        open_prof_btn.connect("clicked", lambda *_: self._open_profiles_folder())

        path_lbl = Gtk.Label(label=f"Stored in: {self._display_profiles_dir()}")
        path_lbl.set_xalign(0)
        path_lbl.set_selectable(True)
        path_lbl.set_wrap(True)
        path_lbl.add_css_class("gtm-card-sub")

        custom_hdr = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        custom_hdr.append(make_section_header("Saved Custom Profiles", right_widget=open_prof_btn))
        custom_hdr.append(self.custom_count_lbl)
        custom_hdr.append(path_lbl)
        custom_sec.append(custom_hdr)

        self.custom_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        custom_sec.append(self.custom_list_box)
        root.append(custom_sec)

        # ------------------------------------------------------------------
        # App Appearance (Obsidian default / Dark / Light / System)
        # ------------------------------------------------------------------
        app_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        app_sec.append(make_section_header("App Appearance"))

        app_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        app_card.add_css_class("gtm-card")

        app_info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        app_info.set_hexpand(True)
        app_info.set_valign(Gtk.Align.CENTER)
        app_t = Gtk.Label(label="Interface Theme")
        app_t.set_xalign(0)
        app_t.add_css_class("gtm-card-title")
        app_info.append(app_t)
        app_sub = Gtk.Label(label="Defaults to Obsidian. Switch to Light, Dark, or follow your System theme.")
        app_sub.set_xalign(0)
        app_sub.set_wrap(True)
        app_sub.add_css_class("gtm-card-sub")
        app_info.append(app_sub)
        app_card.append(app_info)

        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        seg.add_css_class("gtm-segmented")
        seg.set_valign(Gtk.Align.CENTER)
        for key, label in _APPEARANCE_OPTIONS:
            btn = Gtk.Button(label=label)
            btn.add_css_class("gtm-seg-btn")
            btn.connect("clicked", lambda _b, k=key: self._select_app_theme(k))
            seg.append(btn)
            self._theme_buttons[key] = btn
        app_card.append(seg)
        app_sec.append(app_card)
        root.append(app_sec)

        self._sync_theme_buttons(app_config.get_ui_theme())

        if not defer_refresh:
            self.refresh()

    def _sync_theme_buttons(self, active: str) -> None:
        for k, btn in self._theme_buttons.items():
            if k == active:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

    def _select_app_theme(self, key: str) -> None:
        self._sync_theme_buttons(key)
        if self.on_theme_changed is not None:
            self.on_theme_changed(key)
        else:
            app_config.set_ui_theme(key)

    def refresh(self) -> None:
        self._sync_theme_buttons(app_config.get_ui_theme())

        ud = profiles.get_user_default_profile()
        if ud:
            self.user_def_sub.set_text(
                f"GTK: {ud.gtk_theme or '-'} • Shell: {ud.shell_theme or '-'} • Icons: {ud.icon_theme or '-'}"
            )
        else:
            self.user_def_sub.set_text("Not saved yet — click Update to save your current customized look")

        while (c := self.custom_list_box.get_first_child()) is not None:
            self.custom_list_box.remove(c)

        user_def_path = profiles.get_user_default_path().resolve()
        items = [(p, prof) for p, prof in profiles.list_profiles() if p.resolve() != user_def_path]
        self.custom_count_lbl.set_text(
            f"{len(items)} saved profile" if len(items) == 1 else f"{len(items)} saved profiles"
        )

        if not items:
            self.custom_list_box.append(
                make_empty_card(
                    "No custom profiles yet",
                    "Click '+ Save Snapshot' above to store your active desktop configuration.",
                )
            )
            return

        for path, prof in items:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
            card.add_css_class("gtm-card")

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            info.set_hexpand(True)
            info.set_valign(Gtk.Align.CENTER)
            t = Gtk.Label(label=esc(prof.name))
            t.set_use_markup(True)
            t.set_xalign(0)
            t.add_css_class("gtm-section-title")
            info.append(t)

            s = Gtk.Label(
                label=esc(f"GTK: {prof.gtk_theme or '-'} • Shell: {prof.shell_theme or '-'} • Icons: {prof.icon_theme or '-'}")
            )
            s.set_use_markup(True)
            s.set_xalign(0)
            s.set_wrap(True)
            s.add_css_class("gtm-card-sub")
            info.append(s)
            card.append(info)

            btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btns.set_valign(Gtk.Align.CENTER)

            apply_btn = Gtk.Button(label="Apply")
            apply_btn.add_css_class("gtm-btn-primary")
            apply_btn.connect("clicked", lambda _b, p=prof: self._apply(p))
            btns.append(apply_btn)

            export_btn = Gtk.Button.new_from_icon_name("document-save-as-symbolic")
            export_btn.add_css_class("gtm-btn-icon")
            export_btn.set_tooltip_text("Export profile JSON")
            export_btn.connect("clicked", lambda _b, fp=path: self._export(fp))
            btns.append(export_btn)

            del_btn = Gtk.Button.new_from_icon_name("user-trash-symbolic")
            del_btn.add_css_class("gtm-btn-icon")
            del_btn.add_css_class("gtm-btn-trash")
            del_btn.set_tooltip_text("Delete profile")
            del_btn.connect("clicked", lambda _b, fp=path, nm=prof.name: self._confirm_delete(fp, nm))
            btns.append(del_btn)

            card.append(btns)
            self.custom_list_box.append(card)

    def _display_profiles_dir(self) -> str:
        p = profiles.PROFILES_DIR.resolve()
        home = Path.home().resolve()
        try:
            return f"~/{p.relative_to(home)}"
        except ValueError:
            return str(p)

    def _open_profiles_folder(self) -> None:
        profiles.PROFILES_DIR.mkdir(parents=True, exist_ok=True)
        Gio.AppInfo.launch_default_for_uri(profiles.PROFILES_DIR.resolve().as_uri(), None)

    def open_save_snapshot_dialog(self) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading("Save Profile Snapshot")
        dialog.set_body(
            "Snapshots your active GTK theme, Shell theme, Libadwaita override, Icons, Cursors, "
            "Fonts, and Wallpaper. External wallpapers are copied safely into ~/.local/share/backgrounds.\n\n"
            f"Saved to: {self._display_profiles_dir()}"
        )
        entry = Gtk.Entry()
        entry.set_placeholder_text("e.g. Dracula Work Setup")
        entry.set_activates_default(True)
        dialog.set_extra_child(entry)

        dialog.add_response("cancel", "Cancel")
        dialog.add_response("save", "Save Snapshot")
        dialog.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("save")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._on_save_dialog_response(r, entry.get_text()))
        dialog.present(self.get_parent_window())

    def _on_save_dialog_response(self, response: str, raw_name: str) -> None:
        if response != "save":
            return
        name = raw_name.strip()
        if not name:
            self.on_toast("Please enter a profile name.")
            return
        prof = profiles.capture_current_profile(name)
        profiles.save_profile(prof)
        self.on_toast(f"Saved profile '{prof.name}'")
        self.refresh()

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

    def _apply(self, prof: profiles.ThemeProfile) -> None:
        try:
            notes = profiles.apply_profile(prof)
            self.on_toast(f"Applied '{prof.name}' ({len(notes)} settings updated)")
            self.on_refresh_all()
        except Exception as exc:
            self.on_toast(f"Failed to apply profile: {exc}")

    def _confirm_delete(self, path: Path, name: str) -> None:
        dialog = Adw.AlertDialog()
        dialog.set_heading(f"Delete '{name}'?")
        dialog.set_body("This permanently removes the saved profile JSON file.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: self._do_delete(r, path, name))
        dialog.present(self.get_parent_window())

    def _do_delete(self, response: str, path: Path, name: str) -> None:
        if response != "delete":
            return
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
