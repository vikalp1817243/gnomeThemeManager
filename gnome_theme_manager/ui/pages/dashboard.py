"""Overview & Installer landing page."""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from ...core import extensions, gsettings, installer, previews, profiles, scanner
from ...core.detector import AssetType, DetectedAsset, DetectionSession
from ..utils import esc
from ..widgets import make_accent_dot, make_page_header, make_section_header, make_theme_swatch

_ACCENT_COLORS: list[tuple[str, str]] = [
    ("blue", "#3584e4"),
    ("teal", "#2190a4"),
    ("green", "#3a944a"),
    ("yellow", "#c88800"),
    ("orange", "#e66100"),
    ("red", "#e62d42"),
    ("pink", "#d56199"),
    ("purple", "#9141ac"),
    ("slate", "#6f8396"),
]


class DashboardPage(Gtk.ScrolledWindow):
    """Overview & Installer page matching the Obsidian mockup with full backend capabilities."""

    def __init__(
        self,
        on_toast: Callable[[str], None],
        on_refresh_all: Callable[[], None],
        get_parent_window: Callable[[], Gtk.Window],
        on_navigate: Optional[Callable[[str], None]] = None,
    ):
        super().__init__()
        self.on_toast = on_toast
        self.on_refresh_all = on_refresh_all
        self.get_parent_window = get_parent_window
        self.on_navigate = on_navigate
        self._is_installing = False
        self._pending_session: Optional[DetectionSession] = None
        self._ext_installing = False
        self._swatch_gen = 0
        self.connect("destroy", lambda *_: self._clear_pending_session())

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(1020)
        clamp.set_margin_top(26)
        clamp.set_margin_bottom(36)
        clamp.set_margin_start(28)
        clamp.set_margin_end(28)
        self.set_child(clamp)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        clamp.set_child(root)

        # ------------------------------------------------------------------
        # Header
        # ------------------------------------------------------------------
        backup_btn = Gtk.Button(label="Save Current Profile")
        backup_btn.add_css_class("gtm-btn-secondary")
        backup_btn.set_tooltip_text("Snapshot current desktop look as a backup profile")
        backup_btn.connect("clicked", self._on_quick_backup)
        root.append(
            make_page_header(
                "Overview & Installer",
                "View current desktop setup and install new components",
                right_widget=backup_btn,
            )
        )

        # ------------------------------------------------------------------
        # 1. Current Desktop Setup (4-column grid)
        # ------------------------------------------------------------------
        setup_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        setup_sec.append(make_section_header("Current Desktop Setup"))
        root.append(setup_sec)

        setup_grid = Gtk.FlowBox()
        setup_grid.add_css_class("gtm-flowbox")
        setup_grid.set_selection_mode(Gtk.SelectionMode.NONE)
        setup_grid.set_homogeneous(True)
        setup_grid.set_min_children_per_line(1)
        setup_grid.set_max_children_per_line(4)
        setup_grid.set_column_spacing(12)
        setup_grid.set_row_spacing(12)
        setup_sec.append(setup_grid)

        # Card 1: Color Scheme
        c_scheme = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c_scheme.add_css_class("gtm-card-compact")
        lbl_s_t = Gtk.Label(label="Color Scheme")
        lbl_s_t.set_xalign(0)
        lbl_s_t.add_css_class("gtm-metric-label")
        c_scheme.append(lbl_s_t)

        self.scheme_val_lbl = Gtk.Label(label="Dark Mode")
        self.scheme_val_lbl.set_xalign(0)
        self.scheme_val_lbl.add_css_class("gtm-metric-value")
        c_scheme.append(self.scheme_val_lbl)

        self._scheme_values = ["default", "prefer-dark", "prefer-light"]
        self._scheme_labels = ["Default", "Prefer Dark", "Prefer Light"]
        self.scheme_dd = Gtk.DropDown.new_from_strings(self._scheme_labels)
        self.scheme_dd.add_css_class("gtm-dropdown")
        self.scheme_dd.set_hexpand(True)
        self._scheme_hid = self.scheme_dd.connect("notify::selected", self._on_scheme_changed)
        c_scheme.append(self.scheme_dd)
        setup_grid.append(c_scheme)

        # Card 2: Accent Color (with live colored dot)
        c_accent = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c_accent.add_css_class("gtm-card-compact")
        lbl_a_t = Gtk.Label(label="Accent Color")
        lbl_a_t.set_xalign(0)
        lbl_a_t.add_css_class("gtm-metric-label")
        c_accent.append(lbl_a_t)

        self.accent_val_lbl = Gtk.Label(label="Purple")
        self.accent_val_lbl.set_xalign(0)
        self.accent_val_lbl.add_css_class("gtm-metric-value")
        c_accent.append(self.accent_val_lbl)

        self._accent_values = [c[0] for c in _ACCENT_COLORS]
        self._accent_hex = dict(_ACCENT_COLORS)
        self.accent_dd = self._build_accent_dropdown()
        self.accent_dd.add_css_class("gtm-dropdown")
        self.accent_dd.set_hexpand(True)
        self._accent_hid = self.accent_dd.connect("notify::selected", self._on_accent_changed)
        c_accent.append(self.accent_dd)
        setup_grid.append(c_accent)

        # Card 3: Window Theme
        self.win_theme_card, self.win_theme_lbl, self.win_swatch_box = self._build_theme_summary_card(
            "Window Theme",
            "GTK3 / GTK4",
            is_shell=False,
        )
        setup_grid.append(self.win_theme_card)

        # Card 4: Shell & Dock
        self.shell_theme_card, self.shell_theme_lbl, self.shell_swatch_box = self._build_theme_summary_card(
            "Shell & Dock",
            "GNOME Shell",
            is_shell=True,
        )
        setup_grid.append(self.shell_theme_card)

        # ------------------------------------------------------------------
        # 2. Install Components (Dashed Drop Zone + Inline Toggles)
        # ------------------------------------------------------------------
        install_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        install_sec.append(make_section_header("Install Components"))
        root.append(install_sec)

        outer_drop = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer_drop.add_css_class("gtm-dropzone-outer")
        install_sec.append(outer_drop)

        self.drop_zone = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.drop_zone.add_css_class("gtm-dropzone")
        self.drop_zone.set_halign(Gtk.Align.FILL)
        self.drop_zone.set_valign(Gtk.Align.CENTER)
        outer_drop.append(self.drop_zone)

        cloud_icon = Gtk.Image.new_from_icon_name("gtm-upload-cloud-symbolic")
        cloud_icon.set_pixel_size(44)
        cloud_icon.add_css_class("gtm-dropzone-icon")
        cloud_icon.set_margin_bottom(2)
        self.drop_zone.append(cloud_icon)

        dz_title = Gtk.Label(label="Drag & drop a theme, font, icon pack, or wallpaper")
        dz_title.add_css_class("gtm-section-title")
        dz_title.set_justify(Gtk.Justification.CENTER)
        dz_title.set_wrap(True)
        self.drop_zone.append(dz_title)

        dz_sub = Gtk.Label(
            label="Supports .zip, .tar.gz, .tar.xz, .tar.bz2, .tar.zst, .7z, .ttf, .otf, .png, .jpg, .webp"
        )
        dz_sub.add_css_class("gtm-card-sub")
        dz_sub.set_justify(Gtk.Justification.CENTER)
        dz_sub.set_wrap(True)
        self.drop_zone.append(dz_sub)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_row.set_halign(Gtk.Align.CENTER)
        btn_row.set_margin_top(10)

        self.choose_file_btn = Gtk.Button(label="Choose File...")
        self.choose_file_btn.add_css_class("gtm-btn-secondary")
        self.choose_file_btn.connect("clicked", lambda *_: self.open_file_dialog())
        btn_row.append(self.choose_file_btn)

        self.choose_dir_btn = Gtk.Button(label="Choose Folder...")
        self.choose_dir_btn.add_css_class("gtm-btn-secondary")
        self.choose_dir_btn.connect("clicked", lambda *_: self.open_folder_dialog())
        btn_row.append(self.choose_dir_btn)

        self.drop_zone.append(btn_row)

        drop_target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop_target.connect("drop", self._on_drop_files)
        drop_target.connect("enter", lambda *_: (self.drop_zone.add_css_class("drag-over"), Gdk.DragAction.COPY)[1])
        drop_target.connect("leave", lambda *_: self.drop_zone.remove_css_class("drag-over"))
        self.drop_zone.add_controller(drop_target)

        # Inline two-toggle strip footer (always side-by-side in one row)
        toggle_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        toggle_strip.add_css_class("gtm-dropzone-footer")
        toggle_strip.set_homogeneous(True)
        outer_drop.append(toggle_strip)

        left_tog = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        left_tog.set_margin_end(12)
        self.auto_apply_sw = Gtk.Switch()
        self.auto_apply_sw.set_active(True)
        self.auto_apply_sw.set_valign(Gtk.Align.CENTER)
        left_tog.append(self.auto_apply_sw)
        lbl_aa = Gtk.Label(label="Apply automatically after install")
        lbl_aa.set_xalign(0)
        lbl_aa.set_hexpand(True)
        lbl_aa.set_wrap(True)
        lbl_aa.add_css_class("gtm-card-title")
        left_tog.append(lbl_aa)
        toggle_strip.append(left_tog)

        right_tog = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        right_tog.add_css_class("gtm-col-sep")
        right_tog.set_margin_start(12)
        right_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        right_inner.set_margin_start(14)
        self.system_wide_sw = Gtk.Switch()
        self.system_wide_sw.set_active(False)
        self.system_wide_sw.set_valign(Gtk.Align.CENTER)
        right_inner.append(self.system_wide_sw)
        lbl_sw = Gtk.Label(label="Install for all users (requires admin)")
        lbl_sw.set_xalign(0)
        lbl_sw.set_hexpand(True)
        lbl_sw.set_wrap(True)
        lbl_sw.add_css_class("gtm-card-title")
        right_inner.append(lbl_sw)
        right_tog.append(right_inner)
        toggle_strip.append(right_tog)

        # Subtle collapsible manual path bar (preserves power-user workflow without cluttering mockup)
        path_exp = Gtk.Expander(label="Or paste a local archive / folder path")
        path_exp.add_css_class("gtm-card-sub")
        path_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        path_row.set_margin_top(8)
        self.path_entry = Gtk.Entry()
        self.path_entry.set_hexpand(True)
        self.path_entry.set_placeholder_text("/home/user/Downloads/my-theme.tar.xz")
        self.path_entry.connect("activate", lambda *_: self._install_from_entry())
        path_row.append(self.path_entry)
        self.install_btn = Gtk.Button(label="Preview & Install")
        self.install_btn.add_css_class("gtm-btn-primary")
        self.install_btn.connect("clicked", lambda *_: self._install_from_entry())
        path_row.append(self.install_btn)
        path_exp.set_child(path_row)
        install_sec.append(path_exp)

        # ------------------------------------------------------------------
        # 3. Below the fold: Ubuntu Dock Controls (when available)
        # ------------------------------------------------------------------
        self.dock_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.dock_section.set_margin_top(6)
        self.dock_section.append(
            make_section_header("Ubuntu Dock", "Quick customization for the Ubuntu Dock panel")
        )
        self.dock_group = Adw.PreferencesGroup()
        self.dock_section.append(self.dock_group)
        root.append(self.dock_section)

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
            self.dock_section.set_visible(False)

        # ------------------------------------------------------------------
        # 4. Advanced Desktop Compatibility
        # ------------------------------------------------------------------
        compat_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        compat_sec.append(
            make_section_header(
                "Advanced Desktop Compatibility",
                "Optional fixes if modern Ubuntu apps, Snaps, or Flatpaks don't match your theme",
            )
        )
        root.append(compat_sec)

        enhance_group = Adw.PreferencesGroup()
        compat_sec.append(enhance_group)

        self.gtk4_row = Adw.ActionRow()
        self.gtk4_row.set_title("Modern Apps Override (GTK4 / Libadwaita)")
        self.gtk4_clear_btn = Gtk.Button(label="Reset to Default")
        self.gtk4_clear_btn.add_css_class("gtm-btn-secondary")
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
        legacy_btn.add_css_class("gtm-btn-secondary")
        legacy_btn.set_valign(Gtk.Align.CENTER)
        legacy_btn.connect("clicked", self._on_sync_legacy)
        legacy_row.add_suffix(legacy_btn)
        enhance_group.add(legacy_row)

        self.user_theme_ext_row = Adw.ActionRow()
        self.user_theme_ext_row.set_title("User Themes Extension (for Top Bar / Shell)")
        self.user_theme_ext_btn = Gtk.Button(label="Enable")
        self.user_theme_ext_btn.add_css_class("gtm-btn-primary")
        self.user_theme_ext_btn.set_valign(Gtk.Align.CENTER)
        self.user_theme_ext_btn.connect("clicked", self._on_fix_user_theme_ext)
        self.user_theme_ext_row.add_suffix(self.user_theme_ext_btn)
        enhance_group.add(self.user_theme_ext_row)

        # ------------------------------------------------------------------
        # 5. Where to Download Themes, Icons, Cursors & Fonts
        # ------------------------------------------------------------------
        sources_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sources_sec.append(
            make_section_header(
                "Where to Download Assets",
                "Download any archive from these sites, then drop it above to install",
            )
        )
        root.append(sources_sec)

        sources_group = Adw.PreferencesGroup()
        sources_sec.append(sources_group)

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
            open_btn.add_css_class("gtm-btn-icon")
            open_btn.set_tooltip_text(f"Open {url}")
            open_btn.set_valign(Gtk.Align.CENTER)
            open_btn.connect("clicked", lambda _b, u=url: Gio.AppInfo.launch_default_for_uri(u, None))
            srow.add_suffix(open_btn)
            sources_group.add(srow)

        self.refresh()

    # ------------------------------------------------------------------
    # Card Builders
    # ------------------------------------------------------------------

    def _build_accent_dropdown(self) -> Gtk.DropDown:
        model = Gtk.StringList.new([c[0] for c in _ACCENT_COLORS])
        factory = Gtk.SignalListItemFactory()

        def _setup(_f, list_item: Gtk.ListItem) -> None:
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            box.set_valign(Gtk.Align.CENTER)
            dot_wrap = Gtk.Box()
            lbl = Gtk.Label()
            lbl.set_xalign(0)
            box.append(dot_wrap)
            box.append(lbl)
            list_item.set_child(box)

        def _bind(_f, list_item: Gtk.ListItem) -> None:
            str_obj = list_item.get_item()
            if str_obj is None:
                return
            name = str_obj.get_string()
            box = list_item.get_child()
            dot_wrap = box.get_first_child()
            lbl = dot_wrap.get_next_sibling()
            while (child := dot_wrap.get_first_child()) is not None:
                dot_wrap.remove(child)
            dot_wrap.append(make_accent_dot(self._accent_hex.get(name, "#8b5cf6"), size=12))
            lbl.set_text(name.title())

        factory.connect("setup", _setup)
        factory.connect("bind", _bind)
        dd = Gtk.DropDown(model=model, factory=factory)
        dd.set_list_factory(factory)
        return dd

    def _build_theme_summary_card(
        self,
        caption: str,
        sub_text: str,
        is_shell: bool,
    ) -> tuple[Gtk.Button, Gtk.Label, Gtk.Box]:
        btn = Gtk.Button()
        btn.set_has_frame(False)
        btn.add_css_class("gtm-card-compact")
        btn.set_tooltip_text("Click to open Themes")
        btn.connect("clicked", lambda *_: self.on_navigate("themes") if self.on_navigate else None)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        outer.set_hexpand(True)

        top = Gtk.Label(label=caption)
        top.set_xalign(0)
        top.add_css_class("gtm-metric-label")
        outer.append(top)

        name_lbl = Gtk.Label(label="Default")
        name_lbl.set_xalign(0)
        name_lbl.set_ellipsize(3)  # Pango.EllipsizeMode.END
        name_lbl.add_css_class("gtm-metric-value")
        outer.append(name_lbl)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bottom.set_margin_top(4)
        sub_lbl = Gtk.Label(label=sub_text)
        sub_lbl.set_xalign(0)
        sub_lbl.set_valign(Gtk.Align.START)
        sub_lbl.set_hexpand(True)
        sub_lbl.add_css_class("gtm-card-sub")
        bottom.append(sub_lbl)

        swatch_box = Gtk.Box()
        swatch_box.set_valign(Gtk.Align.END)
        placeholder = previews.ThemePalette(
            bg="#26262b",
            header="#33303d",
            accent="#8b5cf6" if is_shell else "#6272a4",
            fg="#e4e4e7",
            dots=("#e4e4e7", "#a78bfa", "#5eead4") if is_shell else ("#e4e4e7", "#9ca3af", "#6b7280"),
        )
        swatch_box.append(make_theme_swatch(placeholder, width=48, height=34, is_shell=is_shell))
        bottom.append(swatch_box)

        outer.append(bottom)
        btn.set_child(outer)
        return btn, name_lbl, swatch_box

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        scheme = gsettings.get_color_scheme()
        idx = self._scheme_values.index(scheme) if scheme in self._scheme_values else 0
        self.scheme_dd.handler_block(self._scheme_hid)
        self.scheme_dd.set_selected(idx)
        self.scheme_dd.handler_unblock(self._scheme_hid)
        self.scheme_val_lbl.set_text(
            "Dark Mode" if scheme == "prefer-dark" else ("Light Mode" if scheme == "prefer-light" else "System Default")
        )

        accent = gsettings.get_accent_color()
        aidx = self._accent_values.index(accent) if accent in self._accent_values else 0
        self.accent_dd.handler_block(self._accent_hid)
        self.accent_dd.set_selected(aidx)
        self.accent_dd.handler_unblock(self._accent_hid)
        self.accent_val_lbl.set_text((accent or "Blue").title())

        active_gtk = gsettings.get_gtk_theme() or "Default"
        active_shell = gsettings.get_shell_theme() or "Default"
        self.win_theme_lbl.set_text(active_gtk)
        self.shell_theme_lbl.set_text(active_shell)

        self._refresh_swatches_async(active_gtk, active_shell)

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

    def _refresh_swatches_async(self, gtk_name: str, shell_name: str) -> None:
        self._swatch_gen += 1
        gen = self._swatch_gen

        def worker():
            all_t = {t.name: t for t in scanner.scan_gtk_themes()}
            w_pal = previews.extract_theme_palette(all_t[gtk_name], is_shell=False) if gtk_name in all_t else None
            s_pal = previews.extract_theme_palette(all_t[shell_name], is_shell=True) if shell_name in all_t else None

            def _apply():
                if gen != self._swatch_gen:
                    return False
                if w_pal is not None:
                    while (c := self.win_swatch_box.get_first_child()) is not None:
                        self.win_swatch_box.remove(c)
                    self.win_swatch_box.append(make_theme_swatch(w_pal, width=48, height=34, is_shell=False))
                if s_pal is not None:
                    while (c := self.shell_swatch_box.get_first_child()) is not None:
                        self.shell_swatch_box.remove(c)
                    self.shell_swatch_box.append(make_theme_swatch(s_pal, width=48, height=34, is_shell=True))
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Public Installer Hooks (reused by Sidebar '+', Fonts, Wallpapers)
    # ------------------------------------------------------------------

    def open_file_dialog(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Theme Archive, Font, or Wallpaper")
        dialog.open(self.get_parent_window(), None, self._on_file_picked)

    def open_folder_dialog(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Select Theme, Icon, Cursor, or Font Folder")
        dialog.select_folder(self.get_parent_window(), None, self._on_folder_picked)

    def trigger_install_path(self, path: Path) -> None:
        if self._is_installing:
            self.on_toast("An installation is already in progress.")
            return
        self.path_entry.set_text(str(path))
        self._preview_and_confirm(path)

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    def _set_busy(self, busy: bool) -> None:
        self._is_installing = busy
        self.install_btn.set_sensitive(not busy)
        self.choose_file_btn.set_sensitive(not busy)
        self.choose_dir_btn.set_sensitive(not busy)
        self.install_btn.set_label("Working..." if busy else "Preview & Install")

    def _on_quick_backup(self, _btn) -> None:
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        name = f"Backup {stamp}"
        prof = profiles.capture_current_profile(name)
        profiles.save_profile(prof)
        self.on_toast(f"Saved '{name}' in Profiles!")
        self.on_refresh_all()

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
        self.drop_zone.remove_css_class("drag-over")
        if self._is_installing:
            self.on_toast("An installation is already in progress.")
            return False
        if isinstance(value, Gdk.FileList):
            files = value.get_files()
            if files:
                path = files[0].get_path()
                if path:
                    self.trigger_install_path(Path(path))
                    return True
        return False

    def _on_file_picked(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            gfile = dialog.open_finish(result)
            if gfile and gfile.get_path():
                self.trigger_install_path(Path(gfile.get_path()))
        except Exception:
            pass

    def _on_folder_picked(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        try:
            gfile = dialog.select_folder_finish(result)
            if gfile and gfile.get_path():
                self.trigger_install_path(Path(gfile.get_path()))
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
            action = f"Copy permanently to {loc}/themes/{asset.name}"
            if auto_apply:
                action += f"\n   Will change: {effect}"
            return f"• Theme '{asset.name}'\n   {action}"

        if asset.asset_type == AssetType.ICON_THEME:
            action = f"Copy permanently to {loc}/icons/{asset.name}"
            if auto_apply:
                action += "\n   Will change: Folders & App Icons" + (" + Mouse Pointer" if asset.has_cursors else "")
            return f"• Icon Pack '{asset.name}'\n   {action}"

        if asset.asset_type == AssetType.CURSOR_THEME:
            action = f"Copy permanently to {loc}/icons/{asset.name}"
            if auto_apply:
                action += "\n   Will change: Mouse Pointer"
            return f"• Cursor Pack '{asset.name}'\n   {action}"

        if asset.asset_type == AssetType.FONT:
            return f"• Font '{asset.name}' ({asset.details})\n   Copy permanently to {loc}/fonts & refresh font cache"

        if asset.asset_type == AssetType.WALLPAPER:
            action = "Copy permanently to ~/.local/share/backgrounds"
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
        auto_apply = self.auto_apply_sw.get_active()
        system_wide = self.system_wide_sw.get_active()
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
                body = "\n\n".join(lines) + "\n\nOriginal downloads can be safely deleted after install."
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
                    summary = f"Installed {len(session.assets)} item(s) permanently." + (" Applied!" if auto_apply else "")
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

    def _on_scheme_changed(self, dd: Gtk.DropDown, _pspec) -> None:
        idx = dd.get_selected()
        if 0 <= idx < len(self._scheme_values):
            val = self._scheme_values[idx]
            try:
                gsettings.set_color_scheme(val)
                self.scheme_val_lbl.set_text(
                    "Dark Mode" if val == "prefer-dark" else ("Light Mode" if val == "prefer-light" else "System Default")
                )
                self.on_toast(f"Light / Dark mode set to {val}")
            except Exception as exc:
                self.on_toast(f"Error: {exc}")

    def _on_accent_changed(self, dd: Gtk.DropDown, _pspec) -> None:
        idx = dd.get_selected()
        if 0 <= idx < len(self._accent_values):
            val = self._accent_values[idx]
            try:
                gsettings.set_accent_color(val)
                self.accent_val_lbl.set_text(val.title())
                self.on_toast(f"Accent color set to {val}")
            except Exception as exc:
                self.on_toast(f"Accent color not supported or failed: {exc}")

    def _on_clear_gtk4(self, _btn) -> None:
        msg = installer.clear_gtk4_override()
        self.on_toast(msg)
        self.refresh()

    def _on_flatpak_toggled(self, row: Adw.SwitchRow, _pspec) -> None:
        want = row.get_active()
        try:
            msg = installer.enable_flatpak_theming() if want else installer.disable_flatpak_theming()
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
